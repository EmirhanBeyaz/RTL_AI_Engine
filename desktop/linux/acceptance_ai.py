"""Exercise the DT-02 workflow in the real WebKitGTK desktop application."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from desktop.linux.acceptance import Scenario, check
from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import DiskReserve, sha256

PROFILE = PROJECT / "configs/demo_job_profiles.json"


class DesktopAI(Scenario):
    def input(self, field, value):
        self.js(f"""(() => {{const e=document.getElementById({json.dumps(field)});
            e.value={json.dumps(value)}; e.dispatchEvent(new Event('input',{{bubbles:true}})); return true;}})()""")

    def choose_zip(self, name, sources, *, top=None, inspect=False, order=(), includes=(), params=None):
        self.navigate("import")
        archive = self.output / f"{name}.zip"
        with ZipFile(archive, "x", ZIP_DEFLATED) as zipfile:
            for logical, path in sources.items():
                zipfile.writestr(logical, path.read_bytes() if isinstance(path, Path) else path)
        self.input("import-name", name)
        if top:
            self.input("import-top", top)
        if inspect:
            self.js("document.getElementById('import-inspection').click(); true")
        self.input("import-order", "\n".join(order))
        self.input("import-includes", ", ".join(includes))
        self.input("import-parameters", json.dumps(params or {}))
        picker = self.app.web.connect("run-file-chooser", lambda _, request: (request.select_files([str(archive)]), True)[1])
        try:
            self.js("document.getElementById('import-files').click(); true")
            self.text(archive.name)
        finally:
            self.app.web.disconnect(picker)
        self.click("Discover source files and tops")
        self.text("Detected top candidates")
        self.click("Register project")
        project = check(lambda: next((r for r in self.data("/v1/projects")["projects"] if r["configuration"]["name"] == name), None),
                        f"{name} could not be registered")
        self.record(name + "_zip", input_sha256=sha256(archive), files=len(project["files"]),
                    revision_sha256=project["revision_sha256"], profile=project["id"])
        return project["id"]

    def probe(self, model):
        self.navigate("models")
        self.click("Load desktop models")
        self.text(model)
        self.js(f"""[...document.querySelectorAll('tr')].find(tr=>tr.cells[0]?.textContent==={json.dumps(model)})
            .querySelectorAll('button')[1].click(); true""")
        state = check(lambda: self.js(f"""(() => {{const row=[...document.querySelectorAll('tr')]
            .find(tr=>tr.cells[0]?.textContent==={json.dumps(model)});
            return row?.querySelector('.badge')?.textContent; }})()"""), f"{model} inference", 42)
        self.record("probe_" + model, status=state, scope="synthetic_inference", evidence=self.js(
            f"[...document.querySelectorAll('tr')].find(tr=>tr.cells[0]?.textContent==={json.dumps(model)}).innerText"))
        return state

    def inspect_design(self, profile, label):
        job = self.start_job(profile, operation="inspect", label="Inspect Design")
        _, result = self.result(job)
        if result["status"] != "PASS":
            self.record(label + "_elaboration", status=result["status"], job=job)
            return
        row = self.data("/v1/jobs/" + job)
        self.navigate("hardware", job)
        self.click("Load hardware knowledge")
        self.text("Context digest")
        self.screenshot(label + "-hierarchy")
        self.record(label + "_elaboration", job=job, hkl_sha256=row["outcome"]["artifacts"]["hardware_knowledge"]["sha256"],
                    source_manifest=result["source_manifest"]["digest"])

    def run_ai(self, pico):
        self.app.register(None)
        self.app.activate()
        self.connected()
        assert self.js("document.querySelectorAll('#navigation a').length") == 22
        for model in ("qwen05_cpu", "qwen05_gpu", "qwen15_gpu"):
            self.probe(model)
        self.screenshot("model-manager")
        self.navigate("models")
        self.click("Load desktop models")
        self.input("local-workflow-id", "dt02_acceptance")
        self.select("local-role-generate", "qwen05_cpu")
        self.select("local-role-review", "qwen15_cpu")
        self.select("local-role-analysis", "qwen15_cpu")
        self.input("local-budget-calls", "4")
        self.js("document.getElementById('local-native-fallback').click(); true")
        self.click("Save workflow")
        self.text("dt02_acceptance")
        self.record("workflow_persistence", scope="saved", roles=["generate", "review", "analysis"])
        pilot = json.loads((PROJECT / "configs/cv32e40p_pilot.json").read_text())
        source = pilot["source_set"]
        core = self.choose_zip("cv32e40p_fpu0", {**{path: PROJECT / path for path in source["files"]},
                              "LICENSE": PROJECT / "third_party/cv32e40p/LICENSE"},
                              top=pilot["top"], inspect=True, order=source["files"],
                              includes=source["include_dirs"], params=pilot["parameters"])
        self.inspect_design(core, "cv32e40p")
        if pico:
            other = self.choose_zip("picorv32", {"picorv32.v": pico}, top="picorv32", inspect=True)
            self.inspect_design(other, "picorv32")
        project = self.choose_zip("dt02_user_mux", {
            "rtl/mux_top.sv": "module mux_top(input logic s, input logic [7:0] a,b, output logic [7:0] y); "
                              "assign y = s ? a : b; endmodule\n",
            "LICENSE.txt": "This fixture is used under the project demonstration terms.\n",
        })
        self.navigate("studio")
        self.select("profile", project)
        self.select("workflow", "dt02_acceptance")
        self.click("Measure reference")
        self.text("Mapped, pre-route")
        self.click("Ask local AI")
        check(lambda: self.js("document.querySelector('#reference-section')?.innerText.includes('Suggested value')"),
              "Studio parameters", 50)
        self.js("document.querySelector('#reference-section table').scrollIntoView({block:'center'}); true")
        self.screenshot("studio-advice")
        old_jobs = len(self.data("/v1/jobs")["jobs"])
        self.click("Apply all suggestions")
        assert len(self.data("/v1/jobs")["jobs"]) == old_jobs
        assert self.js("document.getElementById('max_area_um2').value !== ''")
        self.select("mode", "area")
        self.input("max_area_um2", "150")
        assert self.js("document.getElementById('max_area_um2').value === '150'")
        assert self.js("""(() => { const e=[...document.querySelectorAll('label')].find(
            n=>n.textContent.includes('Export and reimport')); e.querySelector('input').click(); return true; })()""")
        assert self.http("/v1/jobs", method="POST", body={"profile": project, "operation": "optimize",
            "desktop_workflow": "dt02_acceptance", "allow_remote_source": True})[0] == 400
        self.click("Start Optimization")
        job = check(lambda: next((r for r in self.data("/v1/jobs")["jobs"]
                                 if r["profile"] == project and r["operation"] == "optimize"), None), "Model optimization submitted")
        check(lambda: (value if (value := self.data("/v1/jobs/" + job["id"]))["status"]
                    not in {"QUEUED", "RUNNING", "CANCELLING"} else None), "Model optimization ended", 95)
        result = self.data("/v1/jobs/" + job["id"] + "/result")
        events = result.get("orchestration", {}).get("events", [])
        calls = [c for event in events for c in event.get("provider_calls", [])]
        real = [c for c in calls if c["model"] and c.get("transport_calls")]
        self.record("imported_ai", status="PASS" if real else "PARTIAL", job=job["id"], native=result["status"], calls=Counter(
            f"{c['model']}:{c['status']}" for c in calls), source_sharing=result["source_sharing_authorized"],
            export=result.get("export", {}).get("reimport"))
        self.navigate("workflow", job["id"])
        self.screenshot("imported-workflow")


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--picorv32", type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    DiskReserve(output).check(120 * 2**20)
    output.mkdir(parents=True)
    test = DesktopAI(output, PROFILE)
    try:
        test.run_ai(args.picorv32)
        test.evidence["status"] = "PASS" if all(value["status"] == "PASS" for value in test.evidence["cases"].values()) else "PARTIAL"
    except Exception as error:
        test.evidence.update(status="PARTIAL", blocker=str(error))
        raise
    finally:
        test.save()
        if test.app.engine:
            test.app.engine.dispose()
        test.app.quit()


if __name__ == "__main__":
    main()
