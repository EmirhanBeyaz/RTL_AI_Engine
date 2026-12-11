"""Versioned objective policy for verified, comparable RTL measurements."""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class Metric:
    unit: str
    direction: str = "min"
    nonnegative: bool = True
    tolerance: float = 1e-9


METRICS = {
    "delay_ns": Metric("ns"),
    "critical_path_delay_ns": Metric("ns"),
    "worst_slack_ns": Metric("ns", "max", False),
    "hold_worst_slack_ns": Metric("ns", "max", False),
    "standard_cell_area_um2": Metric("um2"),
    "power_mw": Metric("mW"),
}
AREA, DELAY, POWER = "standard_cell_area_um2", "delay_ns", "power_mw"
CONSTRAINTS = {"max_area_um2": (AREA, "max"), "max_delay_ns": (DELAY, "max"),
               "max_power_mw": (POWER, "max"), "min_setup_slack_ns": ("worst_slack_ns", "min"),
               "min_hold_slack_ns": ("hold_worst_slack_ns", "min")}
MODES = {"performance", "area", "power", "balanced", "custom", "pareto"}
STAGES = {"mapped", "placement_cts", "post_route"}
PATH_CLASSES = {"all", "input_output", "input_register", "register_output", "register_register"}
TIMING = {DELAY, "critical_path_delay_ns", "worst_slack_ns", "hold_worst_slack_ns"}


def finite(value):
    return type(value) in (int, float) and (not isinstance(value, int) or value.bit_length() <= 1023) and math.isfinite(value)


def metric_value(name, value):
    return finite(value) and (not METRICS[name].nonnegative or value >= 0)


def _metric(value):
    if isinstance(value, dict):
        key = value.get("metric")
        if (not isinstance(key, str) or key not in METRICS or set(value) != {"metric", "unit", "direction"}
                or value["unit"] != METRICS[key].unit or value["direction"] != METRICS[key].direction):
            raise ValueError("Metric unit or direction differs from its definition")
        return key
    if not isinstance(value, str) or value not in METRICS:
        raise ValueError("Unknown objective metric")
    return value


@dataclass(frozen=True)
class ObjectivePlan:
    mode: str
    objectives: tuple
    constraints: tuple
    weights: tuple
    stage: str
    path_class: str
    scope_kind: str
    scope_target: str

    @classmethod
    def parse(cls, value):
        fields = {"schema_version", "mode", "objectives", "constraints", "weights", "measurement_stage", "timing_path_class", "scope"}
        if not isinstance(value, dict) or set(value) - fields or type(value.get("schema_version")) is not int or value["schema_version"] != 1:
            raise ValueError("Invalid objective policy v1")
        mode, stage, path = value.get("mode"), value.get("measurement_stage", "mapped"), value.get("timing_path_class", "all")
        if (not isinstance(mode, str) or mode not in MODES or not isinstance(stage, str) or stage not in STAGES
                or not isinstance(path, str) or path not in PATH_CLASSES):
            raise ValueError("Invalid objective mode, stage or timing path class")
        scope = value.get("scope")
        if (not isinstance(scope, dict) or set(scope) != {"kind", "target"} or scope["kind"] not in ("design", "module", "instance", "core")
                or not isinstance(scope["target"], str) or not scope["target"].strip() or len(scope["target"]) > 256):
            raise ValueError("An explicit design, module, instance or core scope is required")
        defaults = {"performance": [DELAY], "area": [AREA], "power": [POWER], "pareto": [DELAY, AREA]}
        requested = value.get("objectives", defaults.get(mode, []))
        if not isinstance(requested, list):
            raise ValueError("Expected an ordered objective list")
        objectives = tuple(_metric(item) for item in requested)
        if len(set(objectives)) != len(objectives):
            raise ValueError("Objective metrics must be unique")
        if (mode == "performance" and (len(objectives) != 1 or objectives[0] not in TIMING)
                or mode in {"area", "power"} and list(objectives) != defaults[mode]
                or mode == "custom" and not objectives or mode == "pareto" and len(objectives) < 2):
            raise ValueError("Objective list is incompatible with this mode")
        weights = value.get("weights", {DELAY: 1, AREA: 1, POWER: 1} if mode == "balanced" else {})
        if (not isinstance(weights, dict) or mode != "balanced" and (weights or "weights" in value)
                or set(weights) - {DELAY, AREA, POWER} or any(not finite(w) or w < 0 for w in weights.values())):
            raise ValueError("Invalid balanced weights")
        if mode == "balanced":
            if objectives or not any(weights.values()):
                raise ValueError("Balanced mode uses the positive weights to derive objectives")
            scale = max(weights.values())
            ratios = {k: w / scale for k, w in weights.items()}
            total = sum(ratios.values())
            objectives = tuple(k for k in (DELAY, AREA, POWER) if weights.get(k, 0))
            weights = {k: ratios[k] / total for k in objectives}
            if any(w == 0 for w in weights.values()):
                raise ValueError("Balanced weight disparity exceeds numeric resolution")
        hard = value.get("constraints", {})
        if (not isinstance(hard, dict) or set(hard) - CONSTRAINTS.keys()
                or any(not metric_value(CONSTRAINTS[name][0], number) for name, number in hard.items())):
            raise ValueError("Invalid hard constraint")
        return cls(mode, objectives, tuple(sorted(hard.items())), tuple(weights.items()), stage, path, scope["kind"], scope["target"])

    def describe(self):
        return {"schema_version": 1, "name": "multi_objective", "mode": self.mode, "measurement_stage": self.stage,
                "timing_path_class": self.path_class, "scope": {"kind": self.scope_kind, "target": self.scope_target},
                "objectives": [{"metric": k, "unit": METRICS[k].unit, "direction": METRICS[k].direction} for k in self.objectives],
                "constraints": dict(self.constraints), "weights": dict(self.weights)}

    def validate_live(self, top):
        if self.scope_kind not in {"module", "design"} or self.scope_target != top:
            raise ValueError("Live optimization scope must match the authorized design top")


@dataclass(frozen=True)
class Observation:
    name: str
    metrics: dict
    stage: str
    context_sha256: str | None
    scope: tuple
    timing_path_class: str
    rtl: str
    mapped: str
    binding: str
    measurement: str
    physical: str = "NOT_APPLICABLE"
    power_profile: dict | None = None
    recipe_feasible: bool = True
    completion: str = "PASS"


def power_context(profile):
    if not isinstance(profile, dict) or set(profile) != {"method", "activity_sha256", "liberty_sha256", "voltage_v", "temperature_c", "frequency_mhz"}:
        return None
    method = profile["method"]
    if method not in ("activity_based", "vectorless"):
        return None
    for field in ("activity_sha256", "liberty_sha256"):
        digest = profile[field]
        if not isinstance(digest, str) or len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest):
            return None
    if any(not finite(profile[field]) for field in ("voltage_v", "temperature_c", "frequency_mhz")):
        return None
    if profile["voltage_v"] <= 0 or profile["frequency_mhz"] <= 0:
        return None
    return profile


def _facts(row, reference, plan, required, diagnostic):
    gates = {"rtl": row.rtl, "rtl_to_mapped": row.mapped, "binding": row.binding,
             "measurement": row.measurement, "physical": row.physical, "evaluation": row.completion}
    failures = [f"{key}={status}" for key, status in gates.items()
                if status != "PASS" and (key != "physical" or plan.stage != "mapped")]
    comparable = []
    if row.stage != plan.stage or row.stage != reference.stage:
        comparable.append("MEASUREMENT_STAGE_MISMATCH")
    if not row.context_sha256 or row.context_sha256 != reference.context_sha256:
        comparable.append("MEASUREMENT_CONTEXT_MISMATCH")
    if row.scope != (plan.scope_kind, plan.scope_target) or row.scope != reference.scope:
        comparable.append("SCOPE_MISMATCH")
    if TIMING & required and (row.timing_path_class != plan.path_class or row.timing_path_class != reference.timing_path_class):
        comparable.append("TIMING_PATH_CLASS_UNAVAILABLE")
    profile = power_context(row.power_profile)
    if POWER in required and (profile is None or profile != power_context(reference.power_profile)):
        comparable.append("POWER_PROFILE_MISSING_OR_INCOMPARABLE")
    if POWER in required and profile and profile["method"] == "vectorless":
        failures.append("POWER_VECTORLESS_DIAGNOSTIC_ONLY")
    hard_rejection = row.binding != "PASS" or row.rtl == "FAIL" or row.mapped == "FAIL"
    missing = sorted(k for k in required if not metric_value(k, row.metrics.get(k)))
    checks = []
    for name, bound in plan.constraints:
        metric, direction = CONSTRAINTS[name]
        value = row.metrics.get(metric)
        if metric in missing:
            status = "NOT_EVALUABLE"
        else:
            epsilon = METRICS[metric].tolerance
            passes = value <= bound + epsilon if direction == "max" else value >= bound - epsilon
            status = "PASS" if passes else "FAIL"
        checks.append({"constraint": name, "metric": metric, "value": value if metric not in missing else None,
                       "limit": bound, "unit": METRICS[metric].unit, "status": status})
    failed_constraints = (not row.recipe_feasible or any(c["status"] == "FAIL" for c in checks)) and not diagnostic
    if diagnostic:
        # Imported diagnostics still disclose constraints and cannot become accepted designs.
        failed_constraints = any(c["status"] == "FAIL" for c in checks)
    usable = not (comparable or missing or failed_constraints)
    status = ("REJECTED" if hard_rejection or failures and not diagnostic else "NOT_EVALUABLE" if comparable or missing
              else "INFEASIBLE" if failed_constraints else "DIAGNOSTIC" if diagnostic else "FEASIBLE")
    return {"name": row.name, "status": status, "gates": gates, "gate_reasons": failures,
            "comparison_reasons": comparable, "missing_metrics": missing, "constraints": checks,
            "recipe_feasible": row.recipe_feasible, "metrics": {k: v for k, v in row.metrics.items() if k in METRICS and metric_value(k, v)},
            "normalized_costs": {}, "objective_score": None, "pareto": None, "fully_accepted": False,
            "scoreable": usable and not hard_rejection and (diagnostic or not failures)}


def _better(left, right, tolerances, *, pareto=False):
    comparisons = [(-1 if a < b - e else 1 if a > b + e else 0) for a, b, e in zip(left, right, tolerances, strict=True)]
    if pareto:
        # Exact weak ordering avoids cycles from tolerance in several dimensions.
        return -1 in comparisons and all(a <= b for a, b in zip(left, right, strict=True))
    return next((n for n in comparisons if n), 0) == -1


def _rank(vectors, epsilons, reference):
    remaining = set(vectors)
    order = []
    while remaining:
        shortlist = remaining
        for index, epsilon in enumerate(epsilons):
            best = min(vectors[name][index] for name in shortlist)
            shortlist = {name for name in shortlist if vectors[name][index] <= best + epsilon}
            if len(shortlist) == 1:
                break
        winner = min(shortlist, key=lambda name: (name != reference, name))
        order.append(winner)
        remaining.remove(winner)
    return order


def decide(plan, reference, candidates, *, diagnostic=False):
    """Return auditable decisions. Diagnostic observations can never be selected."""
    observations = (reference, *candidates)
    if len({row.name for row in observations}) != len(observations):
        raise ValueError("Duplicate observation name")
    required = set(plan.objectives) | {CONSTRAINTS[k][0] for k, _ in plan.constraints}
    rows = [_facts(o, reference, plan, required, diagnostic) for o in observations]
    objective_vectors = {}
    weights = dict(plan.weights)
    for observation, row in zip(observations, rows, strict=True):
        if not row["scoreable"]:
            continue
        values = tuple(observation.metrics[k] for k in plan.objectives)
        if weights:
            if any(not metric_value(k, reference.metrics.get(k)) or reference.metrics[k] <= 0 for k in weights):
                row.update(status="NOT_EVALUABLE", scoreable=False, comparison_reasons=["NONPOSITIVE_OR_MISSING_NORMALIZATION_REFERENCE"])
                continue
            costs = {k: observation.metrics[k] / reference.metrics[k] for k in weights}
            score = sum(weights[k] * costs[k] for k in weights)
            if not finite(score):
                row.update(status="NOT_EVALUABLE", scoreable=False, comparison_reasons=["NORMALIZED_COST_OUT_OF_RANGE"])
                continue
            values = (score,)
            row["normalized_costs"] = costs
        else:
            values = tuple(-v if METRICS[k].direction == "max" else v for k, v in zip(plan.objectives, values, strict=True))
        row["objective_score"] = values[0] if len(values) == 1 else list(values)
        objective_vectors[row["name"]] = values
    epsilons = (1e-9,) if weights else tuple(METRICS[k].tolerance for k in plan.objectives)
    selection_order = _rank(objective_vectors, epsilons, reference.name)
    if plan.mode == "pareto":
        front = [name for name in selection_order if not any(_better(other, objective_vectors[name], epsilons, pareto=True)
                 for other in objective_vectors.values())]
        for row in rows:
            if row["name"] in objective_vectors:
                row["pareto"] = "NONDOMINATED" if row["name"] in front else "DOMINATED"
    else:
        front = []
    selected = None
    if diagnostic:
        status = "DIAGNOSTIC" if selection_order else "NOT_EVALUABLE"
    elif not selection_order:
        status = "NOT_EVALUABLE" if any(row["status"] == "NOT_EVALUABLE" for row in rows) else "NO_FEASIBLE_SOLUTION"
    else:
        baseline = objective_vectors.get(reference.name)
        pool = front if plan.mode == "pareto" else selection_order
        if baseline is None and rows[0]["status"] == "INFEASIBLE":
            selected = pool[0]
        elif baseline is not None:
            selected = next((name for name in pool if _better(objective_vectors[name], baseline, epsilons,
                                                              pareto=plan.mode == "pareto")), reference.name)
        status = "NOT_EVALUABLE" if selected is None else "NO_IMPROVEMENT" if selected == reference.name else "IMPROVED"
    for row in rows:
        row["fully_accepted"] = selected == row["name"]
        if row["fully_accepted"]:
            row["decision"] = ("REFERENCE_RETAINED" if selected == reference.name else
                               "FEASIBLE_REPLACEMENT" if reference.name not in objective_vectors else "OBJECTIVE_IMPROVEMENT")
        elif row["status"] == "FEASIBLE":
            row["decision"] = "NOT_SELECTED_BY_OBJECTIVE"
        else:
            row["decision"] = row["status"]
    return {"schema_version": 1, "status": status, "policy": plan.describe(), "reference": reference.name, "selected": selected,
            "diagnostic": diagnostic, "ranking": selection_order, "pareto_front": front, "observations": rows}
