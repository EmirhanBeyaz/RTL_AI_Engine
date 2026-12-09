"""Explicit provider assignment for the module optimization roles."""
from dataclasses import asdict, dataclass
import hashlib
import json
import math
from pathlib import Path

from .candidate_providers import EDIT_TOKEN_LIMIT, ChatProvider, DeterministicRegionProvider, Location, OllamaProvider
from .experiment_manager import fingerprint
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
    return identity


@dataclass(frozen=True)
class ModelRoutes:
    repair: object | None = None
    reviewer: object | None = None
    review_seconds: float = 25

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
        if self.reviewer is not None:
            providers["review"] = self.reviewer
        locations = {provider.identity.location for provider in providers.values()}
        if locations - {Location.LOCAL} and allow_remote_source is not True:
            raise ValueError("Every remote role requires explicit source sharing authorization")
        return {"schema_version": 1, "mode": "HYBRID" if len(locations) > 1 else next(iter(locations)),
                "roles": {role: describe_provider(provider) for role, provider in providers.items()},
                "review_seconds": self.review_seconds if self.reviewer is not None else None}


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


def load_model_routes(path):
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
