"""SQLite experiment index; full evidence remains in persistent run directories."""
import json
from pathlib import Path
import sqlite3
from contextlib import contextmanager


class ExperimentStore:
    def __init__(self, path):
        self.path = Path(path).resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS experiments (
                    id TEXT PRIMARY KEY, name TEXT NOT NULL, top_module TEXT NOT NULL,
                    started_utc TEXT NOT NULL, finished_utc TEXT, status TEXT NOT NULL,
                    result_path TEXT NOT NULL, comparison_key TEXT, summary_json TEXT
                );
                CREATE TABLE IF NOT EXISTS trials (
                    experiment_id TEXT NOT NULL REFERENCES experiments(id),
                    name TEXT NOT NULL, source_sha256 TEXT NOT NULL,
                    formal_status TEXT, synthesis_status TEXT, cell_count INTEGER,
                    eligible INTEGER NOT NULL, result_json TEXT NOT NULL,
                    PRIMARY KEY (experiment_id, name)
                );
            """)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def begin(self, report):
        with self.connect() as db:
            db.execute("INSERT INTO experiments(id,name,top_module,started_utc,status,result_path) VALUES(?,?,?,?,?,?)",
                       (report["run_id"], report["name"], report["top"], report["started_utc"],
                        "RUNNING", report["result_path"]))

    def finish(self, report):
        with self.connect() as db:
            updated = db.execute("""UPDATE experiments SET finished_utc=?,status=?,comparison_key=?,summary_json=?
                                    WHERE id=? AND status='RUNNING'""",
                                 (report["finished_utc"], report["status"], report.get("comparison_key"),
                                  json.dumps(report, ensure_ascii=False), report["run_id"]))
            if updated.rowcount != 1:
                raise ValueError("Experiment must exist and can be finalized only once")
            for trial in report.get("trials", []):
                db.execute("INSERT INTO trials VALUES(?,?,?,?,?,?,?,?)",
                           (report["run_id"], trial["name"], trial["source_sha256"],
                            trial.get("equivalence", {}).get("status"),
                            trial.get("synthesis", {}).get("status"),
                            trial.get("synthesis", {}).get("metrics", {}).get("cell_count"),
                            int(trial.get("eligible", False)), json.dumps(trial, ensure_ascii=False)))

    def list(self, limit=20):
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise ValueError("limit must be an integer in [1, 1000]")
        with self.connect() as db:
            return [dict(row) for row in db.execute("""SELECT id,name,top_module,started_utc,status,result_path
                                                     FROM experiments ORDER BY started_utc DESC,id DESC LIMIT ?""", (limit,))]

    def get(self, run_id):
        with self.connect() as db:
            row = db.execute("SELECT * FROM experiments WHERE id=?", (run_id,)).fetchone()
        if row is None:
            raise ValueError(f"Experiment not found: {run_id}")
        if not row["summary_json"]:
            return dict(row)
        report = json.loads(row["summary_json"])
        original_path = report.get("result_path")
        if original_path and original_path != row["result_path"]:
            old_root = str(Path(original_path).parent)
            new_root = str(Path(row["result_path"]).parent)

            def relocate(value):
                if isinstance(value, str) and (value == old_root or value.startswith(old_root + "/")):
                    return new_root + value[len(old_root):]
                if isinstance(value, dict):
                    return {key: relocate(item) for key, item in value.items()}
                if isinstance(value, list):
                    return [relocate(item) for item in value]
                return value

            report = relocate(report)
            report["artifact_relocation"] = {"original_run_directory": old_root, "current_run_directory": new_root}
        return report

    def compare(self, left_id, right_id):
        left, right = self.get(left_id), self.get(right_id)
        if left.get("status") != "PASS" or right.get("status") != "PASS":
            raise ValueError("Only completed, accepted experiment runs can be compared")
        if not left.get("comparison_key") or left["comparison_key"] != right.get("comparison_key"):
            raise ValueError("Incompatible reference, parameters, recipe, or toolchain; metric comparison refused")
        metric = left.get("comparison_context", {}).get("metric", "generic_cell_count")
        if metric == "standard_cell_area_um2":
            return {"comparable": True, "metric": metric, "left": {"run_id": left_id, "best": left["best"]},
                    "right": {"run_id": right_id, "best": right["best"]},
                    "area_delta_um2": right["best"][metric] - left["best"][metric],
                    "delay_delta_ns": right["best"]["delay_ns"] - left["best"]["delay_ns"]}
        return {"comparable": True, "metric": "generic_cell_count",
                "left": {"run_id": left_id, "best": left["best"]},
                "right": {"run_id": right_id, "best": right["best"]},
                "cell_count_delta": right["best"]["cell_count"] - left["best"]["cell_count"]}
