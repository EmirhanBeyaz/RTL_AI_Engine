"""Run the four beginner scenarios and help acceptance in an actual GTK/WebKit window."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path

from desktop.linux.acceptance import check
from desktop.linux.acceptance_ai import DesktopAI, PROFILE
from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import DiskReserve, sha256

SAMPLES = PROJECT / "docs/sunum/ornekler"


class Presentation(DesktopAI):
    def set_language(self, locale):
        self.select("language", locale)
        check(lambda: self.js("document.documentElement.lang") == locale, "Language changed")

    def open_help(self):
        self.js("document.getElementById('open-help').click(); true")
        check(lambda: self.js("document.activeElement?.id") == "help-title", "Help heading receives focus")

    def sample(self, name, archive, top=None):
        self.navigate("import")
        self.input("import-name", name)
        picker = self.app.web.connect("run-file-chooser", lambda _, request:
                                     (request.select_files([str(archive)]), True)[1])
        try:
            self.js("document.getElementById('import-files').click(); true")
            self.text(archive.name)
        finally:
            self.app.web.disconnect(picker)
        if top:
            self.js("document.getElementById('import-inspection').click(); true")
            self.input("import-top", top)
        self.click("Discover source files and tops")
        self.text("Detected top candidates")
        if top:
            self.set_language("tr")
            self.screenshot("zip-kesfi")
            self.set_language("en")
        self.click("Register project")
        row = check(lambda: next((project for project in self.data("/v1/projects")["projects"]
                                  if project.get("configuration", {}).get("name") == name), None), name)
        assert row["configuration"]["license_files"]
        self.record(name + "_zip", archive_sha256=sha256(archive), source_files=len(row["files"]),
                    revision_sha256=row["revision_sha256"])
        return row["id"]

    def new_job(self, operation):
        known = {row["id"] for row in self.data("/v1/jobs")["jobs"]}
        self.click({"optimize": "Start Optimization", "evaluate": "Evaluate"}[operation])
        return check(lambda: next((row["id"] for row in self.data("/v1/jobs")["jobs"]
                                  if row["id"] not in known and row["operation"] == operation), None), operation)

    def run_presentation(self):
        self.app.register(None)
        self.app.activate()
        self.connected()
        self.text("Welcome to RTL AI Engine")
        self.set_language("tr")
        self.open_help()
        self.text("İlk deneyimi yapmak istiyorum")
        self.text("NOT_EVALUABLE")
        self.screenshot("yardim")
        self.js("window.dispatchEvent(new KeyboardEvent('keydown', {key:'Escape'})); true")
        check(lambda: self.js("document.activeElement?.id") == "open-help", "Escape returns focus")
        self.open_help()
        self.click("Akademik Demo")
        self.text("4 bitlik ALU ile başlayın")
        self.click("ALU alan deneyini hazırla")
        assert self.js("document.querySelector('#mode')?.value") == "area"
        assert not self.data("/v1/jobs")["jobs"]
        self.set_language("en")
        job = self.new_job("optimize")
        self.terminal(job, "COMPLETED", timeout=75)
        _, result = self.result(job)
        assert result["status"] == "IMPROVED"
        assert result["trials"][0]["technology_measurement"]["metrics"]["standard_cell_area_um2"] == 86.45
        assert result["best"]["metrics"]["standard_cell_area_um2"] == 80.066
        self.navigate("metrics", job)
        self.text("80.066")
        self.set_language("tr")
        self.screenshot("alu-sonuc")
        self.record("A_alu", native=result["status"], area_before=86.45, area_after=80.066,
                    arrival_before=result["trials"][0]["technology_measurement"]["metrics"]["delay_ns"],
                    arrival_after=result["best"]["metrics"]["delay_ns"], job=job)
        self.set_language("en")
        self.navigate("demo")
        self.click("Prepare the faulty ALU check")
        negative = self.new_job("evaluate")
        self.terminal(negative, "COMPLETED", timeout=75)
        _, evaluated = self.result(negative)
        bad = next(row for row in evaluated["trials"] if row["name"] == "shift_bug")
        assert bad["equivalence"]["status"] == "FAIL"
        assert bad["counterexample_replay"]["status"] == "PASS"
        self.navigate("formal", negative, bad["name"])
        self.text("Mismatch reproduced")
        self.set_language("tr")
        self.screenshot("formel-karsi-ornek")
        proof = bad["counterexample_replay"]
        self.record("D_negative", job=negative, eqy="FAIL", replay="PASS",
                    inputs=proof.get("inputs"), outputs=proof.get("outputs"))
        self.set_language("en")
        pico = self.sample("PicoRV32", SAMPLES / "picorv32.zip", top="picorv32")
        self.inspect_design(pico, "C_pico")
        assert self.evidence["cases"]["C_pico_elaboration"]["status"] == "PASS"

        assert self.probe("qwen05_cpu") == "PASS"
        self.set_language("tr")
        self.screenshot("model-yoneticisi")
        self.set_language("en")
        self.input("local-workflow-id", "sunum_cpu")
        self.select("local-role-generate", "qwen05_cpu")
        self.select("local-role-review", "qwen15_cpu")
        self.select("local-role-analysis", "qwen15_cpu")
        self.js("document.getElementById('local-native-fallback').click(); true")
        self.click("Save workflow")
        self.text("sunum_cpu")
        mux = self.sample("MUX 8 bit", SAMPLES / "mux8.zip")
        self.navigate("studio")
        self.select("profile", mux)
        self.select("workflow", "sunum_cpu")
        self.click("Measure reference")
        self.text("15.694")
        self.click("Ask local AI")
        self.text("Suggested value")
        self.set_language("tr")
        self.js("document.querySelector('#reference-section table').scrollIntoView({block:'center'}); true")
        self.screenshot("hedef-onerileri")
        self.set_language("en")
        before = len(self.data("/v1/jobs")["jobs"])
        self.click("Apply all suggestions")
        assert len(self.data("/v1/jobs")["jobs"]) == before
        self.select("mode", "area")
        self.input("max_area_um2", "150")
        assert self.js("document.getElementById('max_area_um2').value") == "150"
        self.js("""(() => { const label=[...document.querySelectorAll('label')].find(
            element=>element.textContent.includes('Export and reimport')); label.querySelector('input').click(); return true; })()""")
        model_job = self.new_job("optimize")
        self.terminal(model_job, "COMPLETED", timeout=95)
        _, output = self.result(model_job)
        calls = [call for event in output["orchestration"]["events"] for call in event.get("provider_calls", ())]
        assert any(call["model"] and call.get("transport_calls", 0) > 0 for call in calls)
        assert not output["source_sharing_authorized"]
        assert output["export"]["reimport"] == "PASS"
        self.record("B_user_ai", job=model_job, native=output["status"], zip_reimport=output["export"]["reimport"],
                    calls=Counter(f"{call['provider_id']}:{call['status']}" for call in calls))
        self.set_language("tr")
        self.navigate("evidence", model_job)
        self.text("design-export")
        self.screenshot("kanit-ve-zip")
        self.set_language("en")

        for locale in ("en", "tr"):
            self.set_language(locale)
            routes = self.js("[...document.querySelectorAll('#navigation a')].map(a=>[a.hash.split('/')[1],a.title])")
            assert len(routes) == 22
            for name, title in routes:
                self.navigate(name)
                expected = {"en": "Academic Demonstration", "tr": "Akademik Gösterim"}[locale] if name == "demo" else title
                assert self.js("document.querySelector('#workspace h1')?.textContent") == expected, name
            self.evidence["routes"][locale] = len(routes)
        self.open_help()
        self.text("Yardım ve kullanım rehberi")
        old_engine = self.app.engine
        self.app.on_close(restart=True)
        check(lambda: self.app.engine and self.app.engine is not old_engine and self.app.web
              and self.js("document.documentElement.lang === 'tr'"), "Language persisted after restarting", 45)
        assert self.data("/v1/workbench-preferences") == {"language": "tr", "help_seen": True}
        assert not self.js("document.getElementById('welcome-title')")
        self.record("help_and_restart", locales=["en", "tr"], stored_help_dismissal=True)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    options = parser.parse_args()
    output = options.output.resolve()
    DiskReserve(output).check(140 * 2**20)
    output.mkdir(parents=True)
    scenario = Presentation(output, PROFILE)
    try:
        scenario.run_presentation()
        scenario.evidence["status"] = "PASS"
    except Exception as error:
        scenario.evidence.update(status="PARTIAL", blocker=str(error))
        raise
    finally:
        scenario.save()
        if scenario.app.engine:
            scenario.app.engine.dispose()
        scenario.app.quit()


if __name__ == "__main__":
    main()
