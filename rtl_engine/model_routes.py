"""Explicit provider assignment for the module optimization roles."""
from dataclasses import asdict, dataclass
import hashlib
import json
import math
from pathlib import Path
import re

from .candidate_providers import EDIT_TOKEN_LIMIT, ChatProvider, DeterministicRegionProvider, Location, OllamaProvider
from .experiment_manager import fingerprint
from .local_model import ManagedLlama
from .orchestration import OrchestrationPlan
from .provider_policy import ADVISORY_TASKS, FALLBACK_REASONS, ProviderChain, ProviderLimits, UsageLedger, parse_prices
from .rtl_regions import RegionSchedule


def describe_provider(provider):
    identity = asdict(provider.identity)
    endpoint = getattr(provider, "endpoint", None) or getattr(provider, "port", None)
    if endpoint is not None:
        deployment = json.dumps([identity["provider"], identity["location"], endpoint])
        identity["deployment_sha256"] = hashlib.sha256(deployment.encode()).hexdigest()
    if getattr(provider, "proposal_format", None):
        identity["proposal_format"] = provider.proposal_format
    if getattr(provider, "region_schedule", None) is not None:
        identity["region_schedule_sha256"] = fingerprint(asdict(provider.region_schedule))
    if provider.identity.model and (getattr(provider, "proposal_format", None)
                                    or getattr(provider, "matched_generation", False)):
        identity["completion_token_limit"] = EDIT_TOKEN_LIMIT
    if isinstance(provider, ProviderChain):
        identity["chain"] = provider.describe_chain()
    return identity


@dataclass(frozen=True)
class ModelRoutes:
    repair: object | None = None
    reviewer: object | None = None
    review_seconds: float = 25
    tasks: dict | None = None
    choices: dict | None = None
    orchestration: OrchestrationPlan | None = None
    critics: tuple = ()

    def __post_init__(self):
        if self.repair is not None and not callable(getattr(self.repair, "propose", None)):
            raise ValueError("Repair provider must support candidate generation")
        if self.reviewer is not None and not callable(getattr(self.reviewer, "review", None)):
            raise ValueError("Review provider must support structured review")
        if (type(self.review_seconds) not in (int, float) or not math.isfinite(self.review_seconds)
                or not 0 < self.review_seconds <= 120):
            raise ValueError("review_seconds must be finite and in (0, 120]")

    def describe(self, generator, allow_remote_source):
        providers = {"generate": generator, "repair": self.repair if self.repair is not None else generator}
        if self.orchestration and self.repair is None:
            del providers["repair"]
        if self.reviewer is not None:
            providers["review"] = self.reviewer
        active = [*providers.values(), *self.critics]
        if self.orchestration:
            active.extend((self.tasks or {}).values())
        locations = set().union(*(getattr(provider, "locations", {provider.identity.location}) for provider in active))
        if locations - {Location.LOCAL} and allow_remote_source is not True:
            raise ValueError("Every remote role requires explicit source sharing authorization")
        description = {"schema_version": 2 if isinstance(generator, ProviderChain) else 1,
                "mode": "HYBRID" if len(locations) > 1 else next(iter(locations)),
                "roles": {role: describe_provider(provider) for role, provider in providers.items()},
                "review_seconds": self.review_seconds if self.reviewer is not None else None,
                **({"advisory_roles": {role: describe_provider(provider) for role, provider in (self.tasks or {}).items()},
                    "generator_choices": self.choices or {}} if isinstance(generator, ProviderChain) else {})}
        if self.orchestration:
            roles = {role: chain for role, chain in providers.items() if role != "generate"} | (self.tasks or {})
            description["orchestration"] = self.orchestration.describe(roles, self.critics, generator)
            description["critics"] = [describe_provider(critic) for critic in self.critics]
        return description

    def with_replay_control(self, generator, fixture):
        if not self.orchestration:
            return fixture
        if self.orchestration.mode != "critique_repair" or self.choices:
            raise ValueError("Replay control requires a fixed critique/repair profile")
        return ProviderChain((("replay_control", fixture, None),), generator.ledger, set(), task="generate")


def _provider(entry):
    if isinstance(entry, dict) and entry.get("adapter") == "deterministic_regions":
        if set(entry) - {"adapter", "region_schedule"}:
            raise ValueError("Invalid deterministic role fields")
        return DeterministicRegionProvider(region_schedule=_region_schedule(entry))
    if not isinstance(entry, dict) or not isinstance(entry.get("model"), str):
        raise ValueError("Each role needs a provider object and model ID")
    adapter = entry.get("adapter")
    if adapter in ("ollama", "llama_cpp"):
        fields = {"adapter", "model", "port"}
        if adapter == "llama_cpp":
            fields.update(("proposal_format", "matched_generation", "region_schedule"))
        if set(entry) - fields:
            raise ValueError("Invalid local role fields")
        if adapter == "ollama":
            return OllamaProvider(entry["model"], port=entry.get("port", 11434))
        return ChatProvider(entry["model"], Location.LOCAL, port=entry.get("port", 8080),
                            proposal_format=entry.get("proposal_format"),
                            matched_generation=entry.get("matched_generation", False),
                            region_schedule=_region_schedule(entry))
    if adapter not in ("server", "cloud") or set(entry) - {"adapter", "model", "endpoint", "key_env"}:
        raise ValueError("Invalid remote role fields or adapter")
    if not isinstance(entry.get("endpoint"), str) or ("key_env" in entry and not isinstance(entry["key_env"], str)):
        raise ValueError("Remote role requires an HTTPS endpoint and optional key variable name")
    location = Location.SERVER if adapter == "server" else Location.CLOUD
    return ChatProvider(entry["model"], location, endpoint=entry["endpoint"],
                        key_env=entry.get("key_env", "RTL_MODEL_API_KEY" if adapter == "cloud" else None))


def _region_schedule(entry):
    return RegionSchedule.from_manifest(entry["region_schedule"]) if "region_schedule" in entry else None


def load_model_routes(path, choice=None):
    path = Path(path)
    with path.open("rb") as stream:
        data = stream.read(65537)
    if len(data) > 65536:
        raise ValueError("Model routing manifest exceeds 64 KiB")
    def unique_object(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("Model routing manifest contains a duplicate field")
        return result

    config = json.loads(data, object_pairs_hook=unique_object)
    if isinstance(config, dict) and type(config.get("schema_version")) is int and config["schema_version"] == 2:
        return _load_managed_routes(config, path.resolve().parent, choice)
    if choice is not None:
        raise ValueError("Provider selection requires an operator-configured v2 route")
    if (not isinstance(config, dict) or type(config.get("schema_version")) is not int
            or config["schema_version"] != 1 or "generate" not in config
            or set(config) - {"schema_version", "generate", "repair", "review", "review_seconds"}
            or ("review_seconds" in config and "review" not in config)):
        raise ValueError("Invalid model routing manifest v1")
    generator = _provider(config["generate"])
    routes = ModelRoutes(_provider(config["repair"]) if "repair" in config else None,
                         _provider(config["review"]) if "review" in config else None,
                         config.get("review_seconds", 25))
    if (isinstance(routes.repair, DeterministicRegionProvider)
            or any(getattr(role, "region_schedule", None) is not None for role in (routes.repair, routes.reviewer))):
        raise ValueError("Deterministic transformations and region schedules are generator baselines")
    return generator, routes


def _load_managed_routes(config, base, choice, *, private=False):
    pattern = r"[A-Za-z][A-Za-z0-9_-]{0,63}"
    options = {"schema_version", "providers", "roles", "generator_choices", "budget", "fallback_on", "allow_remote_fallback",
               "review_seconds", "orchestration", "critics"}
    entries, bindings = config.get("providers"), config.get("roles")
    if (set(config) - options or not isinstance(entries, dict) or not 1 <= len(entries) <= 8
            or not isinstance(bindings, dict) or "generate" not in bindings or set(bindings) - ({"generate", "repair", "review"} | ADVISORY_TASKS)):
        raise ValueError("Invalid model routing manifest v2")
    ledger = UsageLedger(ProviderLimits.parse(config.get("budget", {})))
    plan = OrchestrationPlan.parse(config["orchestration"], bindings, config.get("critics")) if "orchestration" in config else None
    critic_ids = config.get("critics", [])
    if not isinstance(critic_ids, list) or len(critic_ids) > 1 or (critic_ids and not plan):
        raise ValueError("At most one independent critic may supplement the review role")
    fallback = config.get("fallback_on", [])
    allow_remote = config.get("allow_remote_fallback", False)
    if (type(allow_remote) is not bool or not isinstance(fallback, list)
            or any(not isinstance(x, str) or x not in FALLBACK_REASONS for x in fallback) or len(set(fallback)) != len(fallback)):
        raise ValueError("Invalid fallback triggers or remote fallback permission")
    providers = {}
    for identifier, entry in entries.items():
        if not re.fullmatch(pattern, identifier) or not isinstance(entry, dict):
            raise ValueError("Invalid provider ID or configuration")
        settings = dict(entry)
        prices = parse_prices(settings.pop("prices", None))
        per_model = settings.pop("budget", None)
        if settings.get("adapter") == "llama_cpp_managed":
            allowed = {"adapter", "lock", "device", "context_tokens", "threads", "quantization", "proposal_format",
                       "gpu_layers", "max_ram_bytes", "max_vram_bytes"}
            if private:
                allowed.add("managed_lock")
            if set(settings) - allowed:
                raise ValueError("Invalid managed runtime fields")
            try:
                path = None
                if private and "managed_lock" in settings:
                    lock = settings["managed_lock"]
                else:
                    path = (base / settings["lock"]).resolve(strict=True)
                    with path.open("rb") as stream:
                        data = stream.read(16385)
                    if len(data) > 16384:
                        raise ValueError("Managed runtime lock exceeds its size limit")
                    lock = json.loads(data)
                provider = ManagedLlama(lock, device=settings.get("device", "cpu"), context=settings.get("context_tokens", 4096),
                                        threads=settings.get("threads", 4), quantization=settings["quantization"],
                                        proposal_format=settings.get("proposal_format"), gpu_layers=settings.get("gpu_layers"),
                                        max_ram_bytes=settings.get("max_ram_bytes"), max_vram_bytes=settings.get("max_vram_bytes"))
                provider.configuration_path = path
            except (KeyError, TypeError, OSError) as error:
                raise ValueError("Invalid managed runtime lock") from error
        else:
            context = settings.pop("context_tokens", None)
            if context is not None and (type(context) is not int or not 256 <= context <= 1000000):
                raise ValueError("Invalid provider context limit")
            provider = _provider(settings)
            if context is not None:
                provider.context = context
        providers[identifier] = (identifier, provider, prices)
        if per_model is not None:
            if not provider.identity.model:
                raise ValueError("A model budget requires a model provider")
            provider.provider_ledger = UsageLedger(ProviderLimits.parse(per_model))

    def make_route(task, chain):
        if not isinstance(chain, list) or not chain or any(not isinstance(name, str) or name not in providers for name in chain):
            raise ValueError("A role must name its approved providers in order")
        sources = [providers[name] for name in chain]
        if len(sources) > 1 and not fallback:
            raise ValueError("Fallback triggers are required for multi-provider routes")
        if not allow_remote and any(item[1].identity.location != Location.LOCAL for item in sources[1:]):
            raise ValueError("Remote fallback requires operator opt-in and explicit source authorization")
        return ProviderChain(sources, ledger, set(fallback), task=task)

    variants = config.get("generator_choices", {})
    if not isinstance(variants, dict) or len(variants) > 8 or any(not re.fullmatch(pattern, name) for name in variants):
        raise ValueError("Invalid generator choices")
    choices = {name: make_route("generate", chain) for name, chain in variants.items()}
    if choice is not None and choice not in choices:
        raise ValueError("Provider choice is not configured")
    routes = {role: make_route(role, chain) for role, chain in bindings.items()}
    critics = tuple(make_route("review", [name]) for name in critic_ids)
    if critics and critics[0].identity.model in {p.identity.model for _, p, _ in routes["review"].entries}:
        raise ValueError("An independent critic needs a distinct model")
    generator = routes["generate"] if choice is None else choices[choice]
    others = tuple(routes.get(role) for role in ("repair", "review"))
    shared = [*others, *critics]
    if plan:
        shared.extend(p for role, p in routes.items() if role in ADVISORY_TASKS)
        active = {role: chain for role, chain in routes.items() if role != "generate"}
        for chain in (routes["generate"], *choices.values()):
            plan.describe(active, critics, chain)
    shared_remote = set().union(*(p.locations for p in shared if p))
    descriptions = {name: {**chain.describe_chain(), "requires_remote_source": bool((chain.locations | shared_remote) - {Location.LOCAL})}
                    for name, chain in choices.items()}
    result = ModelRoutes(*others, review_seconds=config.get("review_seconds", 25),
                         tasks={role: provider for role, provider in routes.items() if role in ADVISORY_TASKS},
                         choices=descriptions, orchestration=plan, critics=critics)
    generator.configured_providers = providers
    return generator, result
