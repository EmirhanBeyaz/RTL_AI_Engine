"""Bounded model roles and advisory evidence for module optimization."""
from dataclasses import asdict, dataclass
import time

from .candidate_providers import Abstention, ProviderError
from .execution import ExecutionStopped
from .experiment_manager import fingerprint

MODES = {"deterministic_only", "single_model", "sequential_multi_model", "hybrid", "critique_repair"}


@dataclass(frozen=True)
class OrchestrationPlan:
    mode: str
    max_repair_rounds: int = 0
    max_critique_rounds: int = 0

    @classmethod
    def parse(cls, data, roles, peers):
        if (not isinstance(data, dict) or set(data) - cls.__dataclass_fields__.keys()
                or not isinstance(data.get("mode"), str) or data["mode"] not in MODES):
            raise ValueError("Invalid orchestration mode or fields")
        plan = cls(**data)
        for limit in (plan.max_repair_rounds, plan.max_critique_rounds):
            if type(limit) is not int or not 0 <= limit <= 4:
                raise ValueError("Critique and repair rounds must be in [0, 4]")
        if (bool(plan.max_repair_rounds) != ("repair" in roles)
                or bool(plan.max_critique_rounds) != ("review" in roles)
                or ("cex_analysis" in roles and "repair" not in roles)
                or (peers and "review" not in roles)
                or (plan.mode == "critique_repair" and not {"review", "repair"} <= roles.keys())):
            raise ValueError("Orchestration rounds and role bindings must agree")
        return plan

    def describe(self, roles, peers, generator):
        active = [generator, *roles.values(), *peers]
        models = {provider.identity.model for chain in active for _, provider, _ in chain.entries
                  if provider.identity.model}
        deterministic = any(not provider.identity.model for chain in active for _, provider, _ in chain.entries)
        if ((self.mode == "deterministic_only" and models)
                or (self.mode == "single_model" and (len(models) != 1 or deterministic))
                or (self.mode == "sequential_multi_model" and len(models) < 2)
                or (self.mode == "hybrid" and not (models and deterministic))):
            raise ValueError("Provider assignments do not match the orchestration mode")
        order = [role for role in ("analysis", "generate", "review", "cex_analysis", "repair", "ranking", "explanation")
                 if role == "generate" or role in roles]
        return {**asdict(self), "task_order": order, "managed_models": "sequential_load_and_unload",
                "selection_authority": "native_verification_and_objective"}


def advisory_event(route, role, payload, context, budget, allow_remote_source):
    start = time.monotonic()
    event = {"role": role, "submission_sha256": fingerprint(payload), "context": context,
             "authority": "UNTRUSTED_ADVICE"}
    try:
        result = route.advisory(role, payload, budget, allow_remote_source=allow_remote_source)
        if isinstance(result, Abstention):
            event.update(status="ABSTAIN", reason=result.reason)
        else:
            event.update(status="COMPLETED", advice=result)
    except ProviderError as error:
        event.update(status=error.code)
    except (TypeError, ValueError):
        event.update(status="INVALID_ADVISORY_INPUT")
    except ExecutionStopped as error:
        event.update(status=error.status)
    finally:
        event.update(duration_seconds=round(time.monotonic() - start, 6), provider_calls=list(route.last_calls))
    return event


def critique_consensus(events):
    votes = [event["verdict"] for event in events
             if event.get("status") == "COMPLETED" and event.get("verdict") in {"CONCERNS", "NO_CONCERNS"}]
    status = "CONFLICT" if len(set(votes)) > 1 else "AGREEMENT" if len(votes) > 1 else "SINGLE_OPINION" if votes else "ABSTAIN"
    return {"status": status, "votes": votes, "authority": "UNTRUSTED_ADVICE"}
