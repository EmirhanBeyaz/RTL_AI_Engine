"""Exercise current product endpoints with real tools on trusted EC-17 profiles."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from zipfile import ZipFile

from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import save_json, sha256
from rtl_engine.local_model import local_port


def prepare(root):
    from scripts.audit_ec11 import audit_formal
    from scripts.audit_ec13 import verify_bound_inputs
    from scripts.run_ec13_instances import instance_bundle

    read = lambda path: json.loads(path.read_text())
    history = PROJECT / "artifacts/ec13/20261210-general-purpose-v4"
    out = root / "preparation"
    out.mkdir(parents=True)
    bundle, manifest, target, selected = instance_bundle(history, out)
    bundle["catalog"]["groups"]["lanes"] = selected
    save_json(out / "instance-bundle.json", bundle)
    save_json(out / "source-manifest.json", {**manifest, "candidates": []})
    save_json(out / "fixture-selection.json", selected)

    uart = Path(read(history / "uart/pdr-receipt.json")["result"])
    uart_report = read(uart)
    assert uart_report["status"] == "PASS" and len(uart_report["trials"]) == 1
    measured = uart_report["trials"][0]["technology_measurement"]
    proof = measured["postmap_verification"]
    assert proof["status"] == measured["artifact_binding"]["status"] == "PASS"
    verify_bound_inputs(uart.parent, proof["artifact_sha256"])
    retention = out / "uart-retention.json"
    save_json(retention, {"status": "NO_IMPROVEMENT", "mapped_binding": "PASS", "selected": "reference",
                          "candidates": 0, "scope": uart_report["formal_scope"], "result_sha256": sha256(uart),
                          "source_sha256": uart_report["trials"][0]["source_manifest"]["file_sha256"]})
    profiles = read(PROJECT / "configs/demo_job_profiles.json")
    for row in profiles["profiles"].values():
        row.update(manifest=str(PROJECT / "configs" / row["manifest"]), allow_objective_override=True)
    profiles["profiles"]["parametric"] = {
        "manifest": "source-manifest.json", "instance_bundle": "instance-bundle.json", "operations": ["inspect", "optimize_instance"],
        "target_file": target, "allow_objective_override": True, "timeout_seconds": 70, "candidate_seconds": 35,
        "max_candidates": 1, "objective_policy": {"schema_version": 1, "mode": "area",
                                                   "scope": {"kind": "design", "target": manifest["top"]}}}
    profiles["profiles"]["uart"] = {"manifest": str(history / "manifests/uart.json"), "operations": ["inspect"],
                                   "inspection_receipt": {"path": retention.name, "sha256": sha256(retention)}}
    save_json(out / "profiles.json", profiles)
    dual = PROJECT / "artifacts/ec11/20261209-cv32e40p"
    previous = read(dual / "api-acceptance.json")
    original = dual / "independent/instance-report.json"
    assert sha256(original) == previous["catalog_sha256"]
    catalog = read(original)
    audit = audit_formal(dual)
    save_json(out / "dual-source-audit.json", audit)
    catalog["source_evidence"] = {"source_rtl": audit["status"], "mapped_rtl": audit["new_full_rtl_to_mapped"],
                                  "scope": "Historical EC-11 composition, settled low-phase reset",
                                  "sha256": sha256(out / "dual-source-audit.json")}
    save_json(out / "dual-preview.json", catalog)
    instance, operation = next(iter(previous["preview_direct"].items()))
    save_json(out / "dual-request.json", {
        "scope": {"kind": "selected-core", "id": catalog["hierarchy"]["instances"][instance]["core"]},
        "policy": "instance-specific",
        "edits": [{"operation": operation, "scope": {"kind": "single-instance", "id": instance}, "policy": "instance-specific"}]})


def run(root, hybrid_only=False, lifecycle_only=False):
    token, port = secrets.token_urlsafe(40), local_port()
    state = root / ("hybrid-state" if hybrid_only else "state")
    prep = root / "preparation"
    result = {"jobs": {}, "negatives": {}}
    profiles_name = "profiles.json"
    if hybrid_only:
        from scripts.prepare_ec17_hybrid import hybrid_fixture
        if not (prep / "hybrid-bundle.json").is_file():
            hybrid_fixture(prep, PROJECT / "artifacts/ec13/20261210-general-purpose-v4")
        model = json.loads((prep / "profiles.json").read_text())["profiles"]["parametric"]
        profiles_name = "hybrid-profiles.json"
        save_json(prep / profiles_name, {"schema_version": 1, "profiles": {"hybrid": {**model,
                  "manifest": "hybrid-manifest.json", "instance_bundle": "hybrid-bundle.json"}}})
    if lifecycle_only:
        profiles = json.loads((prep / profiles_name).read_text())
        profiles["profiles"] = {
            "alu4": profiles["profiles"]["alu4"],
            "bounded_decoder": {**profiles["profiles"]["cv32e40p_decoder_rv32imfc"], "timeout_seconds": 1}}
        profiles_name = "lifecycle-profiles.json"
        save_json(prep / profiles_name, profiles)

    def request(path, data=None, headers=None, auth=True, method=None):
        payload = None if data is None else json.dumps(data).encode()
        outgoing = ({"Authorization": "Bearer " + token} if auth else {}) | (headers or {})
        if payload is not None:
            outgoing["Content-Type"] = "application/json"
        req = Request(f"http://127.0.0.1:{port}{path}", headers=outgoing, data=payload, method=method)
        try:
            with urlopen(req, timeout=5) as response:
                raw = response.read()
                return response.status, raw if response.headers.get_content_type() == "application/zip" else json.loads(raw)
        except HTTPError as error:
            return error.code, json.loads(error.read())

    def start(log):
        server = subprocess.Popen([sys.executable, "-m", "rtl_engine", "--db", str(root / "index.sqlite3"),
                                   "serve", "--profiles", str(prep / profiles_name), "--state-root", str(state),
                                   "--port", str(port), "--instance-report", str(prep / "dual-preview.json")],
                                  env={**os.environ, "RTL_ENGINE_API_TOKEN": token}, stdout=log, stderr=subprocess.STDOUT)
        for _ in range(100):
            try:
                if request("/v1/profiles")[0] == 200:
                    return server
            except OSError:
                if server.poll() is not None:
                    raise
                time.sleep(0.1)
        server.terminate()
        server.wait(timeout=8)
        raise RuntimeError("EC-17 API failed readiness")

    def submit(body, key):
        code, data = request("/v1/jobs", body, {"Idempotency-Key": key})
        assert code == 202, data
        return data["id"]

    def job(job_id, *, cancel=False):
        endpoint = "/v1/jobs/" + job_id
        stages = []
        for _ in range(900):
            code, status = request(endpoint)
            assert code == 200, status
            if step := status.get("progress", {}).get("stage"):
                if not stages or step != stages[-1]:
                    stages.append(step)
            if cancel and status["status"] == "RUNNING":
                assert request(endpoint + "/cancel", method="POST")[0] in (200, 202)
                cancel = False
            if status["finished_utc"]:
                code, native = request(endpoint + "/result")
                return {"id": job_id, "queue": status, "stages_observed": stages, "result_http_status": code, "native": native}
            time.sleep(.1)
        raise RuntimeError("EC-17 job did not finish")

    with (root / ("hybrid-server.log" if hybrid_only else "http-server.log")).open("w") as log:
        server = start(log)
        try:
            if hybrid_only:
                plan = json.loads((prep / "hybrid-request.json").read_text())
                code, preview = request("/v1/instance-impact", {"profile": "hybrid", "request": plan})
                assert code == 200 and len(preview["direct"]) == 3 and len(preview["protected"]) == 1
                body = {"profile": "hybrid", "operation": "optimize_instance", "instance_request": plan,
                        "preview_sha256": preview["preview_sha256"]}
                native = job(submit(body, "group-hybrid"))
                save_json(root / "hybrid-http.json", {"preview": preview, "job": native})
                assert native["native"]["trials"][1]["status"] == "PASS"
                assert native["native"]["export"]["reimport"] == "PASS"
                return
            if lifecycle_only:
                body = {"profile": "bounded_decoder", "operation": "optimize"}
                first = submit(body, "deadline")
                unaffected = submit({"profile": "alu4", "operation": "inspect"}, "unaffected")
                original = job(first)
                assert original["queue"]["status"] == "TIMEOUT", original["queue"]
                retry_headers = {"Idempotency-Key": "retry", "Retry-Of": first}
                code, retry = request("/v1/jobs", body, retry_headers)
                assert code == 202, retry
                repeated = request("/v1/jobs", body, retry_headers)
                assert repeated[0] == 202 and repeated[1]["id"] == retry["id"]
                retried = job(retry["id"])
                assert retried["queue"]["status"] == "TIMEOUT", retried["queue"]
                over_limit = request("/v1/jobs", body, {"Idempotency-Key": "retry-again", "Retry-Of": first})
                assert over_limit[0] == 409, over_limit
                after = job(unaffected)
                assert after["native"]["status"] == "PASS"
                save_json(root / "lifecycle-http.json", {"status": "PASS", "initial": original,
                          "retry": retried, "repeated_retry_id": repeated[1]["id"],
                          "over_limit": over_limit, "unaffected": after})
                return
            def record(name, row):
                result["jobs"][name] = row
                save_json(root / "http-evidence.json", result)

            status, catalog = request("/v1/instance-catalog?profile=parametric")
            assert status == 200, catalog
            scope = {"kind": "entire-design", "id": catalog["hierarchy"]["top"]}
            paths = json.loads((prep / "fixture-selection.json").read_text())
            operation, = catalog["operations"]
            definition = catalog["operations"][operation]["definition"]

            def instance_body(policy, selected):
                edit = {"operation": operation, "scope": selected, "policy": policy}
                plan = {"policy": policy, "scope": scope, "edits": [edit]}
                code, impact = request("/v1/instance-impact", {"profile": "parametric", "request": plan})
                assert code == 200, impact
                return {"profile": "parametric", "operation": "optimize_instance", "instance_request": plan,
                        "preview_sha256": impact["preview_sha256"]}, impact

            specific, impact = instance_body("instance-specific", {"kind": "single-instance", "id": paths[0]})
            shared, shared_impact = instance_body("shared", {"kind": "module-definition", "id": definition})
            assert paths[1] in impact["protected"] and sorted(shared_impact["direct"]) == sorted(paths)
            result["instance_preview"] = {"instance_specific": impact, "shared": shared_impact}
            for label, args in {
                "anonymous": ("/v1/projects", None, False),
                "foreign_profile": ("/v1/instance-catalog?profile=missing", None, True),
                "stale": ("/v1/jobs", specific | {"preview_sha256": "bad"}, True),
                "scope": ("/v1/instance-impact", {"profile": "parametric", "request": {
                    **specific["instance_request"], "scope": {"kind": "single-instance", "id": paths[1]}}}, True),
                "external_transfer": ("/v1/jobs", specific | {"allow_remote_source": True}, True),
                "instance_override": ("/v1/jobs", specific | {"model_provider": "arbitrary"}, True),
            }.items():
                result["negatives"][label] = request(args[0], args[1], auth=args[2])
            assert [x[0] for x in result["negatives"].values()] == [401, 400, 400, 400, 400, 400]
            inspection = submit({"profile": "parametric", "operation": "inspect"}, "inspect-instance")
            record("inspect", job(inspection))
            first = submit(specific, "instance-specific")
            other = submit(shared, "instance-shared")
            assert submit(specific, "instance-specific") == first
            result["negatives"]["conflict"] = request("/v1/jobs", shared, {"Idempotency-Key": "instance-specific"})
            assert result["negatives"]["conflict"][0] == 409
            for name, job_id in (("instance_specific", first), ("shared", other)):
                current = job(job_id)
                record(name, current)
                candidate = current["native"]["trials"][1]
                assert candidate["status"] == "PASS", candidate
                assert current["native"]["export"]["reimport"] == "PASS"
                artifact = "verified-candidate-export" if current["native"].get("candidate_export") else "design-export"
                code, payload = request(f"/v1/jobs/{job_id}/artifacts/{artifact}")
                assert code == 200
                with ZipFile(io.BytesIO(payload)) as packed:
                    exported = json.loads(packed.read("project.json"))["reference"]
                    assert exported["files"] == ["specialized.v"]
                    assert {exported["root"] + "/specialized.v", "export-binding.json"} <= set(packed.namelist())
                (root / f"{name}.zip").write_bytes(payload)
                current["download_sha256"] = hashlib.sha256(payload).hexdigest()
                record(name, current)
            result["negatives"]["traversal"] = request(f"/v1/jobs/{first}/artifacts/%2e%2e")
            assert result["negatives"]["traversal"][0] == 404
            user_selection = {"profile": "alu4", "operation": "optimize", "budget": {"candidates": 1, "eda_evaluations": 1}}
            for mode, extras in [("area", {}), ("custom", {"objectives": ["delay_ns", "standard_cell_area_um2"]}),
                                 ("balanced", {"weights": {"delay_ns": 1, "standard_cell_area_um2": 1}}),
                                 ("power", {}), ("pareto", {}), ("infeasible", {"constraints": {"max_area_um2": 0}})]:
                objective = {"schema_version": 1, "mode": "area" if mode == "infeasible" else mode,
                             "scope": {"kind": "module", "target": "alu4"}, **extras}
                record(mode, job(submit(user_selection | {"objective_policy": objective}, "alu-" + mode)))
            decoder = {"profile": "cv32e40p_decoder_rv32imfc", "operation": "optimize",
                       "objective_policy": {"schema_version": 1, "mode": "performance",
                                            "scope": {"kind": "module", "target": "cv32e40p_compressed_decoder"}}}
            record("decoder", job(submit(decoder, "decoder")))
            record("uart_inspect", job(submit({"profile": "uart", "operation": "inspect"}, "uart-inspect")))
            assert result["jobs"]["uart_inspect"]["native"]["recorded_evidence"]["receipt"]["selected"] == "reference"
            assert result["jobs"]["area"]["native"]["status"] == "IMPROVED"
            assert result["jobs"]["decoder"]["native"]["status"] == "IMPROVED"
            assert result["jobs"]["power"]["native"]["status"] == "NOT_EVALUABLE"
            assert result["jobs"]["infeasible"]["native"]["status"] == "NO_FEASIBLE_SOLUTION"
            dual = json.loads((prep / "dual-request.json").read_text())
            result["dual_preview"] = request("/v1/instance-impact", dual)
            assert result["dual_preview"][0] == 200
            result["dual_source"] = request("/v1/instance-catalog")[1]["source_evidence"]
            assert result["dual_source"]["source_rtl"] == "PASS" and result["dual_source"]["mapped_rtl"] == "NOT_RUN"
            stopped = job(submit(specific, "instance-cancel"), cancel=True)
            assert stopped["queue"]["status"] == "CANCELLED" and stopped["result_http_status"] == 404
            record("cancelled", stopped)
        finally:
            server.terminate()
            server.wait(timeout=12)
        server = start(log)
        try:
            assert submit(specific, "instance-specific") == first
            assert request("/v1/jobs/" + first + "/result")[0] == 200
            result.update(status="PASS", persisted_id_after_restart=first)
            save_json(root / "http-evidence.json", result)
        finally:
            server.terminate()
            server.wait(timeout=12)
    assert token not in (root / "http-server.log").read_text()
    assert token not in (root / "http-evidence.json").read_text()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--hybrid", action="store_true")
    parser.add_argument("--lifecycle", action="store_true")
    args = parser.parse_args()
    if args.prepare:
        prepare(args.root.resolve())
    else:
        run(args.root.resolve(), args.hybrid, args.lifecycle)
