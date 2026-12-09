"""Compare blind candidate rankings under a shared native EDA budget."""
import argparse
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
import http.client
import json
import math
from pathlib import Path
from random import Random
from threading import Event
from time import monotonic

from rtl_engine.candidate_providers import DeterministicRegionProvider
from rtl_engine.configuration import load_config
from rtl_engine.eda_runner import EDARunner, PROJECT
from rtl_engine.execution import save_json, sha256
from rtl_engine.experiment_store import ExperimentStore
from rtl_engine.hardware_knowledge import capture_knowledge
from rtl_engine.model_routes import ModelRoutes
from rtl_engine.optimization import AREA, ARRIVAL, ConstrainedMinimum, Limits, measurement_proven, optimize
from rtl_engine.region_transformations import FAMILY_GUIDANCE, common_offer
from rtl_engine.rtl_regions import RegionSchedule, apply_region_edit, capture_regions
from rtl_engine.source_snapshot import create_snapshot
from scripts.run_local_model_demo import offline_model, validate_downloads

MODULES = {
    "compressed_decoder": ("cv32e40p_compressed_decoder_rv32imfc.json", "rtl/cv32e40p_compressed_decoder.sv", 255),
    "popcount": ("cv32e40p_popcnt_ppa_validation.json", "rtl/cv32e40p_popcnt.sv", 160),
}
BUDGETS = (1, 3, 5)
RANDOM_SEEDS = (8401, 8402, 8403, 8404, 8405)
MODEL_SEEDS = (8201, 8201, 8202, 8203)
EDA_CANDIDATE_SECONDS = 110
MODEL_SECONDS = 90
MODEL_TOKENS = 768
RANK_INSTRUCTIONS = (
    "Assign every candidate a priority from 1 to 5 for native evaluation, with 1 the highest priority. "
    "Goal: minimize post-synthesis maximum arrival while satisfying the area limit. "
    "Estimate effect from logic structure; prioritize changes likely to reduce critical logic with small area growth. "
    "All candidates are independent one-edit rewrites against the same source. "
    "Return JSON with decision RANK and a priorities object with exactly one integer per candidate ID. "
    "Equal values are allowed and use the listed order. If unable to rank, return decision ABSTAIN only. "
    "Use only the supplied source facts and no assumed benchmark outcomes."
)


def read_json(path):
    return json.loads(path.read_bytes())


def raw_catalog(config, target, directory):
    directory.mkdir()
    runner = EDARunner(config, directory)
    reference = create_snapshot(config.reference, directory, "reference")
    tools = runner.inspect_tools()
    analysis = runner.analyze("reference", reference)
    sealed = {}
    knowledge = capture_knowledge(runner, reference, analysis["hierarchy"]["path"],
                                  directory / "trials/reference/analysis.ys", analysis,
                                  tools["tools"]["yosys"], sealed)
    catalog = capture_regions(runner, reference, target, knowledge, sealed, "reference", structural=True)
    save_json(directory / "source-evidence.json", {"artifact_sha256": sealed, "ports": analysis["ports"]})
    target_path = directory / reference.prefix / target
    return catalog, target_path.read_bytes().decode("utf-8"), analysis["ports"]


def read_names(region):
    return {signal["name"] for site in region["sites"] for signal in site["reads"]}


def structural_data(region, fanout, guard_use, ports):
    shape = region["structural_sites"][0]
    operand_bits = max((child[1]["width"] for child in shape[3]), default=shape[1]["width"])
    signals = sorted(read_names(region))
    groups = region["sites"]
    direct_outputs = {signal["name"] for site in groups for signal in site["writes"]
                      if ports.get(signal["name"], {}).get("direction") == "output"}
    return {"operand_bits": operand_bits, "elaborated_sites": len(groups),
            "read_signals": signals, "read_fanout": sum(fanout[x] for x in signals),
            "matching_guard_uses": guard_use[region["original"]],
            "max_guard_depth": max(len(site["enclosing_controls"]) for site in groups),
            "direct_outputs": sorted(direct_outputs), "same_expression_sites": region["same_text_regions"]}


def structural_key(candidate):
    """Prefer a wide logic rewrite on a heavily used path before pure commutation."""
    info = candidate["structure"]
    family = candidate["operation"]
    width = info["operand_bits"]
    estimated_savings = {
        "comparison_reduction": max(0, width - 1),
        "one_bit_half_adder": 1,
        "boolean_factoring": 1,
    }.get(family, 0)
    influence = (1 + int(bool(info["direct_outputs"])) + int(info["matching_guard_uses"] > 0))
    return (-estimated_savings * info["elaborated_sites"] * influence,
            -info["matching_guard_uses"], -info["read_fanout"], info["max_guard_depth"], candidate["id"])


def materialize_catalog(config, target, area_limit, directory):
    raw, source, ports = raw_catalog(config, target, directory)
    save_json(directory / "slang-region-catalog.json", raw)
    fanout = Counter(signal for region in raw["regions"] for signal in read_names(region))
    guard_use = Counter(guard["selector"] for region in raw["regions"] for site in region["sites"]
                        for guard in site["enclosing_controls"] if guard["selector"])
    seen, candidates, skipped = {raw["target_sha256"]}, [], []
    for region in raw["regions"]:
        offer = common_offer(region)
        if not offer:
            continue
        try:
            _, receipt = apply_region_edit(source, raw, raw["snapshot_sha256"], [region],
                                           [{"region_id": region["region_id"], "replacement": offer["replacement"]}])
        except ValueError as error:
            skipped.append({"region_id": region["region_id"], "reason": str(error)})
            continue
        target_sha = receipt["candidate_target_sha256"]
        if target_sha in seen:
            skipped.append({"region_id": region["region_id"], "reason": "DUPLICATE_TARGET_SHA256"})
            continue
        seen.add(target_sha)
        candidates.append({
            "id": f"c{len(candidates) + 1:02}", "operation": offer["family"], "region_id": region["region_id"],
            "target_sha256": target_sha, "original": region["original"], "replacement": receipt["replacement"],
            "line": region["source"]["start"][0], "kind": region["kind"],
            "structure": structural_data(region, fanout, guard_use, ports),
        })
    catalog = {"schema_version": 1, "module": config.top, "target": target, "max_area_um2": area_limit,
               "manifest_sha256": sha256(config.path), "reference_sha256": raw["snapshot_sha256"],
               "reference_target_sha256": raw["target_sha256"], "parameters": dict(config.parameters),
               "ports": ports, "candidates": candidates, "excluded": skipped}
    save_json(directory / "candidate-catalog.json", catalog)
    return catalog


def prepare(root):
    root.mkdir(parents=True)
    catalogs = {}
    for name, (manifest, target, cap) in MODULES.items():
        config = load_config(PROJECT / "configs" / manifest)
        catalog = materialize_catalog(config, target, cap, root / name)
        if len(catalog["candidates"]) < 3:
            raise ValueError(f"{name} has fewer than three eligible source edits")
        catalogs[name] = {"candidate_count": len(catalog["candidates"]),
                          "families": dict(Counter(item["operation"] for item in catalog["candidates"])),
                          "sha256": sha256(root / name / "candidate-catalog.json")}
    save_json(root / "pre-registration.json", {
        "status": "LOCKED", "locked_utc": datetime.now(timezone.utc).isoformat(), "catalogs": catalogs,
        "candidate_rule": "All catalog regions with one unanimous typed offer, exact edit admitted, unique resulting target SHA",
        "structural_rank_rule": "estimated operator savings times site count and control/output influence, then guard uses, read fanout, guard depth, source-order ID",
        "program_sha256": sha256(Path(__file__)),
        "diversity_rule": "At least three distinct feasible arrival values and fewer than half the source candidates tied at the optimum",
        "budgets": list(BUDGETS), "random_seeds": list(RANDOM_SEEDS), "model_seeds": list(MODEL_SEEDS),
        "candidate_seconds": EDA_CANDIDATE_SECONDS, "model_seconds": MODEL_SECONDS, "model_tokens": MODEL_TOKENS,
        "chronology": "Complete ranking decisions for both modules before any candidate evaluation. Exhaustive evaluation last.",
        "result_scope": "Binary combinational equivalence, area-constrained Nangate45 post-synthesis arrival for each fixed module",
    })
    print(json.dumps(catalogs), flush=True)


def prompt_for(catalog):
    """Export an allowlisted projection. This function never receives EDA results."""
    candidates = [{key: row[key] for key in ("id", "operation", "original", "replacement", "line", "kind", "structure")}
                  for row in catalog["candidates"]]
    return {"module": catalog["module"], "parameters": catalog["parameters"],
            "max_area_um2": catalog["max_area_um2"], "ports": catalog["ports"], "candidates": candidates,
            "operation_guidance": {family: FAMILY_GUIDANCE[family] for family in sorted({x["operation"] for x in candidates})}}


def rank_response_schema(ids):
    choices = (
        {"decision": {"enum": ["RANK"]},
         "priorities": {"type": "object", "required": ids, "additionalProperties": False,
                        "properties": {item: {"enum": [1, 2, 3, 4, 5]} for item in ids}}},
        {"decision": {"enum": ["ABSTAIN"]}},
    )
    return {"anyOf": [{"type": "object", "required": list(fields), "properties": fields,
                      "additionalProperties": False} for fields in choices]}


def parse_rank(answer, ids):
    if answer == {"decision": "ABSTAIN"}:
        return "ABSTAIN", []
    if not isinstance(answer, dict) or set(answer) != {"decision", "priorities"} or answer["decision"] != "RANK":
        raise ValueError("Invalid ranking response envelope")
    values = answer["priorities"]
    if (not isinstance(values, dict) or set(values) != set(ids)
            or any(type(score) is not int or not 1 <= score <= 5 for score in values.values())):
        raise ValueError("Priorities must cover every offered ID once with integer scores 1–5")
    return "PASS", sorted(ids, key=values.__getitem__)


def model_rank(provider, catalog, seed, receipt_dir):
    ids = [candidate["id"] for candidate in catalog["candidates"]]
    payload = {
        "model": provider.identity.model, "stream": False, "temperature": 0.25, "seed": seed,
        "max_tokens": MODEL_TOKENS, "messages": [{"role": "system", "content": RANK_INSTRUCTIONS},
                                                 {"role": "user", "content": json.dumps(prompt_for(catalog))}],
        "response_format": {"type": "json_object", "schema": rank_response_schema(ids)},
    }
    receipt_dir.mkdir(parents=True)
    request_file = receipt_dir / "request.json"
    save_json(request_file, payload)
    record = {"status": "ERROR", "rank": [], "seed": seed, "model_calls": 1, "tokens": None,
              "request_sha256": sha256(request_file)}
    start = monotonic()
    try:
        scheme, host, port, path = provider.endpoint
        if (scheme, host, path) != ("http", "127.0.0.1", "/v1/chat/completions"):
            raise ValueError("Ranking requires the pinned offline loopback runtime")
        with closing(http.client.HTTPConnection(host, port, timeout=MODEL_SECONDS)) as connection:
            connection.request("POST", path, json.dumps(payload), {"Content-Type": "application/json"})
            response = connection.getresponse()
            data = response.read(256 * 1024 + 1)
            if response.status != 200 or len(data) > 256 * 1024:
                raise ValueError(f"Completion HTTP status {response.status} or response size exceeded")
        result = json.loads(data)
        save_json(receipt_dir / "response.json", result)
        choice, = result["choices"]
        record.update(tokens=result.get("usage"), finish_reason=choice["finish_reason"])
        if choice["finish_reason"] != "stop" or choice["message"].get("tool_calls"):
            raise ValueError("Ranking completion did not stop cleanly")
        answer = json.loads(choice["message"]["content"], object_pairs_hook=unique_object)
        record["status"], record["rank"] = parse_rank(answer, ids)
        record["answer"] = answer
    except TimeoutError:
        record["status"] = "TIMEOUT"
    except (ValueError, KeyError, AttributeError, TypeError, OSError, http.client.HTTPException) as error:
        record["reason"] = str(error)
    record["model_seconds"] = round(monotonic() - start, 6)
    save_json(receipt_dir / "decision.json", record)
    return record


def unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Ranking reply contains duplicate fields")
    return result


def rank_catalogs(root, catalogs, cancel):
    runtime = read_json(PROJECT / "configs/demo_local_model.lock.json")
    validate_downloads(runtime)
    all_plans = {}
    with offline_model(runtime, root, cancel, record="ranker-runtime.json", log="ranker.log",
                       mode="candidate_ranking", ctx_size=16384) as provider:
        for name, catalog in catalogs.items():
            candidates = catalog["candidates"]
            start = monotonic()
            ids = [row["id"] for row in candidates]
            structural = [row["id"] for row in sorted(candidates, key=structural_key)]
            plans = {"structural": {"status": "PASS", "rank": structural, "model_calls": 0,
                                    "ranking_seconds": monotonic() - start}}
            for seed in RANDOM_SEEDS:
                start = monotonic()
                order = Random(seed).sample(ids, len(ids))
                plans[f"random_{seed}"] = {"status": "PASS", "rank": order, "model_calls": 0,
                                           "ranking_seconds": monotonic() - start, "seed": seed}
            for index, seed in enumerate(MODEL_SEEDS, 1):
                arm = f"llm_{index}"
                rank = model_rank(provider, catalog, seed, root / name / "ranks" / arm)
                plans[arm] = {**rank, "ranking_seconds": rank["model_seconds"]}
            plans["exhaustive"] = {"status": "PASS", "rank": ids, "model_calls": 0, "ranking_seconds": 0}
            save_json(root / name / "ranking-plan.json", plans)
            all_plans[name] = plans
    save_json(root / "ranking-lock.json", {
        "finished_utc": datetime.now(timezone.utc).isoformat(),
        "plans_sha256": {name: sha256(root / name / "ranking-plan.json") for name in catalogs},
    })
    return all_plans


def elapsed(start, end):
    if start is None or end is None:
        return None
    return (datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds()


def evaluate_order(name, arm, catalog, plan, root, store, cancel):
    if plan["status"] != "PASS":
        return {"status": plan["status"], "rows": [], "elapsed_seconds": plan["ranking_seconds"]}
    manifest, target, cap = MODULES[name]
    config = load_config(PROJECT / "configs" / manifest)
    if sha256(config.path) != catalog["manifest_sha256"]:
        raise ValueError("Manifest changed after ranking")
    candidates = {row["id"]: row for row in catalog["candidates"]}
    order = plan["rank"] if arm == "exhaustive" else plan["rank"][:max(BUDGETS)]
    queue = [candidates[item] for item in order]
    schedule = RegionSchedule(catalog["reference_sha256"], tuple(row["region_id"] for row in queue))
    limit = Limits(len(queue), 30 + EDA_CANDIDATE_SECONDS * len(queue), EDA_CANDIDATE_SECONDS)
    result = optimize(config, target, DeterministicRegionProvider(region_schedule=schedule),
                      ConstrainedMinimum(ARRIVAL, cap), limit, store, root / name / "eda" / arm,
                      cancel=cancel, model_routes=ModelRoutes())
    reference, *trials = result["trials"]
    if result.get("reference", {}).get("digest") != catalog["reference_sha256"]:
        raise ValueError("EDA reference differs from the locked catalog")
    if not (result["sources_unchanged"] and result["measurement_inputs_unchanged"]
            and result["tool_and_recipe_inputs_unchanged"] and measurement_proven(reference["technology_measurement"])):
        raise ValueError(f"Reference or proof input verification failed for {name}/{arm}")
    by_name = {row["name"]: row for row in trials}
    rows = []
    for entry, attempt in zip(queue, result["attempts"]):
        trial = by_name.get(attempt["name"], {})
        receipt = attempt.get("region_edit")
        if receipt and (receipt["candidate_target_sha256"] != entry["target_sha256"]
                        or receipt["region_id"] != entry["region_id"]):
            raise ValueError("Native evaluation edited a different candidate")
        if trial and not receipt:
            raise ValueError("Native candidate has no typed edit")
        measure = trial.get("technology_measurement", {})
        metrics = measure["metrics"] if measurement_proven(measure) else {}
        if metrics and measure["context_sha256"] != reference["technology_measurement"]["context_sha256"]:
            raise ValueError("Native technology result is incomparable")
        rows.append({
            "id": entry["id"], "candidate": attempt["name"], "target_sha256": entry["target_sha256"],
            "attempt_status": attempt["status"], "scope": attempt.get("scope_validation", "NOT_RUN"),
            "eqy": trial.get("equivalence", {}).get("status", "NOT_RUN"),
            "eqy_replay": trial.get("counterexample_replay", {}).get("status", "NOT_RUN"),
            "technology": measure.get("status", "NOT_RUN"),
            "binding": measure.get("artifact_binding", {}).get("status", "NOT_RUN"),
            "mapped": measure.get("postmap_verification", {}).get("status", "NOT_RUN"),
            "arrival_ns": metrics.get(ARRIVAL), "area_um2": metrics.get(AREA),
            "within_constraints": trial.get("within_constraints"), "eda_seconds": attempt.get("eda_seconds"),
            "started_utc": attempt["started_utc"], "completed_utc": attempt["completed_utc"],
        })
    start, end = result["started_utc"], result["finished_utc"]
    return {"status": result["status"], "rows": rows, "scheduled": order, "started_utc": start, "finished_utc": end,
            "elapsed_seconds": plan["ranking_seconds"] + elapsed(start, end),
            "reference_metrics": reference["technology_measurement"]["metrics"],
            "reference_ready_seconds": result["reference_eda_seconds"],
            "tool_sha256": result["tool_executable_sha256"], "verification_sha256": result["verification_contract_sha256"],
            "measurement_context": result["measurement_context"], "result_path": result["result_path"],
            "result_sha256": sha256(Path(result["result_path"]))}


def kendall_tau(order, truth):
    """Tau-b with objective ties, calculated only over feasible proven candidates."""
    paired = [truth[key] for key in order if key in truth]
    concordant = discordant = ties = 0
    for i, first in enumerate(paired):
        for second in paired[i + 1:]:
            concordant += first < second
            discordant += first > second
            ties += first == second
    non_ties = concordant + discordant
    score = (concordant - discordant) / math.sqrt(non_ties * (non_ties + ties)) if non_ties else None
    return {"tau_b": score, "comparable_candidates": len(paired), "objective_ties": ties}


def prefix_metrics(data, plan, k, reference_arrival, oracle_arrival, oracle_top):
    prefix = data["rows"][:k]
    candidates = [row for row in prefix if row["within_constraints"] and row["arrival_ns"] is not None]
    best = min(candidates, key=lambda row: row["arrival_ns"], default=None)
    if best is not None and best["arrival_ns"] >= reference_arrival:
        best = None
    best_arrival = best["arrival_ns"] if best else reference_arrival
    timing_base = plan["ranking_seconds"]
    if not prefix:
        time_best = None
        time_prefix = timing_base
    else:
        origin = data["started_utc"]
        best_at = best["completed_utc"] if best else prefix[0]["started_utc"]
        time_best = timing_base + elapsed(origin, best_at)
        time_prefix = timing_base + elapsed(origin, prefix[-1]["completed_utc"])
    actual_eqy = [row for row in prefix if row["eqy"] != "NOT_RUN"]
    formal = Counter(row["eqy"] for row in actual_eqy)
    outcomes = Counter(row["attempt_status"] for row in prefix)
    if plan["status"] != "PASS":
        outcomes[plan["status"]] += 1
    return {"budget": k, "evaluations": sum(row["eda_seconds"] is not None for row in prefix),
            "eqy_executions": len(actual_eqy), "attempts_consumed": len(prefix),
            "best_id": best["id"] if best else "reference", "best_arrival_ns": best_arrival,
            "best_area_um2": best["area_um2"] if best else None,
            "gap_ns": best_arrival - oracle_arrival if oracle_arrival is not None else None,
            "gap_pct": (best_arrival / oracle_arrival - 1) * 100 if oracle_arrival else None,
            "top_k_recall": {"n": len({row["id"] for row in prefix} & oracle_top), "N": len(oracle_top)},
            "eqy_status": {key: formal[key] for key in ("PASS", "FAIL", "UNKNOWN", "TIMEOUT", "ERROR")},
            "formal_pass": {"n": formal["PASS"], "N": len(actual_eqy)},
            "improvements": {"n": outcomes["VERIFIED_IMPROVEMENT"], "N": len(prefix)},
            "outcomes": dict(outcomes), "time_to_best_seconds": time_best,
            "time_through_budget_seconds": time_prefix,
            "eda_seconds": sum(row["eda_seconds"] or 0 for row in prefix)}


def summarize_module(catalog, measured, plans):
    exhaustive = measured["exhaustive"]
    identifiers = [row["id"] for row in catalog["candidates"]]
    oracle_rows = {row["id"]: row for row in exhaustive["rows"]}
    complete = (len(oracle_rows) == len(identifiers)
                and all(row["eqy"] == "FAIL" and row["eqy_replay"] == "PASS"
                        or row["arrival_ns"] is not None for row in oracle_rows.values()))
    metrics = exhaustive["reference_metrics"]
    reference = metrics[ARRIVAL]
    truth = {key: r["arrival_ns"] for key, r in oracle_rows.items() if r["within_constraints"]}
    scores = sorted(truth.values())
    oracle = min(reference, min(scores)) if complete and scores else reference if complete else None
    best_ids = [key for key, delay in truth.items() if delay == oracle]
    same_metrics = True
    summaries = {}
    for arm, plan in plans.items():
        data = measured[arm]
        if data["rows"]:
            for field in ("tool_sha256", "verification_sha256", "measurement_context", "reference_metrics"):
                if data[field] != exhaustive[field]:
                    raise ValueError(f"Run {arm} is not comparable in {field}")
            for candidate in data["rows"]:
                original = oracle_rows.get(candidate["id"], {})
                facts = ("attempt_status", "eqy", "arrival_ns", "area_um2", "within_constraints")
                same_metrics &= all(candidate[key] == original.get(key) for key in facts)
        budgets = (len(identifiers),) if arm == "exhaustive" else tuple(k for k in BUDGETS if k <= len(identifiers))
        prefix = {}
        for k in budgets:
            top = {key for key, arrival in truth.items() if arrival <= scores[min(k, len(scores)) - 1]} if complete and scores else set()
            prefix[str(k)] = prefix_metrics(data, plan, k, reference, oracle, top)
        summaries[arm] = {**data, "model_calls": plan["model_calls"], "tokens": plan.get("tokens"),
                          "model_seconds": plan.get("model_seconds"), "ranking_seconds": plan["ranking_seconds"],
                          "rank_status": plan["status"], "rank": plan["rank"], "k": prefix,
                          "rank_correlation": kendall_tau(plan["rank"], truth if complete else {})}
    feasibility_classes = {row["within_constraints"] for row in oracle_rows.values()}
    diverse_outcome = len(set(scores)) >= 3 and len(best_ids) < len(identifiers) / 2
    repeated = plans["llm_1"]["rank"] == plans["llm_2"]["rank"] if all(
        plans[key]["status"] == "PASS" for key in ("llm_1", "llm_2")) else None
    return {"status": "MEASURED" if complete and same_metrics and diverse_outcome else "INCONCLUSIVE",
            "catalog_size": len(identifiers), "exhaustive_complete": complete, "native_repeats_identical": same_metrics,
            "distinct_feasible_arrivals": len(set(scores)), "feasibility_classes": sorted(str(x) for x in feasibility_classes),
            "reference_arrival_ns": reference, "reference_area_um2": metrics[AREA],
            "oracle_arrival_ns": oracle, "oracle_candidate_ids": best_ids,
            "catalog_families": dict(Counter(x["operation"] for x in catalog["candidates"])),
            "same_seed_exact_order_repeat": repeated, "arms": summaries}


def run(root):
    lock = read_json(root / "pre-registration.json")
    if lock["program_sha256"] != sha256(Path(__file__)):
        raise ValueError("Experiment program changed after freezing the catalog")
    catalogs = {name: read_json(root / name / "candidate-catalog.json") for name in MODULES}
    for name in MODULES:
        if sha256(root / name / "candidate-catalog.json") != lock["catalogs"][name]["sha256"]:
            raise ValueError("Candidate catalog changed after freezing")
    cancel = Event()
    plans = rank_catalogs(root, catalogs, cancel)
    store = ExperimentStore(root / "experiments.sqlite3")
    observed = {name: {} for name in MODULES}
    for arm in next(iter(plans.values())):
        for name, catalog in catalogs.items():
            runs = observed[name]
            runs[arm] = evaluate_order(name, arm, catalog, plans[name][arm], root, store, cancel)
            save_json(root / name / "measured-progress.json", runs)
            print(name, arm, runs[arm]["status"], len(runs[arm]["rows"]), flush=True)
    report = {name: summarize_module(catalog, observed[name], plans[name]) for name, catalog in catalogs.items()}
    save_json(root / "comparison.json", {"schema_version": 1, "modules": report,
              "pre_registration_sha256": sha256(root / "pre-registration.json"),
              "ranking_lock_sha256": sha256(root / "ranking-lock.json")})
    print(root / "comparison.json", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("prepare", "run"))
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    root = args.directory.resolve()
    if args.phase == "prepare":
        prepare(root)
    else:
        if (root / "ranking-lock.json").exists() or (root / "ranker-runtime.json").exists():
            parser.error("Preserve the existing execution and choose a fresh directory")
        run(root)


if __name__ == "__main__":
    main()
