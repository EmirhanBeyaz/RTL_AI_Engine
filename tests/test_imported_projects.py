import base64
import io
from pathlib import Path
import stat
from threading import Event
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import pytest

from rtl_engine.eda_runner import PROJECT
from rtl_engine.execution import DiskReserve, DiskReserveError
from rtl_engine.experiment_store import ExperimentStore
from rtl_engine.imported_projects import MAX_FILE, ProjectImportError, ProjectRegistry, parse_project
from rtl_engine.job_service import JobEngine, imported_profile


TOP = b'''\x60include "switches.vh"
module ui02_panel #(parameter integer WIDTH = 4)
    (input logic select_i, input logic [WIDTH-1:0] a, b, output logic [WIDTH-1:0] y);
    logic [WIDTH-1:0] routed;
    ui02_wire #(.WIDTH(WIDTH)) branch (.a(a), .y(routed));
    assign y = select_i ? routed : b;
endmodule
'''
HELPER = b'''module ui02_wire #(parameter integer WIDTH = 4)
    (input wire [WIDTH-1:0] a, output reg [WIDTH-1:0] y);
    always @(*) y = a;
endmodule
'''
HEADER = b"`ifdef FIXTURE\n`define ACTIVE 1\n`endif\n"


def encode(data):
    return base64.b64encode(data).decode("ascii")


def project():
    return {"name": "User Switch Panel", "top": "ui02_panel", "target": "ui02_panel.sv",
            "files": [{"path": name, "data": encode(data)} for name, data in
                      (("ui02_panel.sv", TOP), ("ui02_wire.v", HELPER), ("switches.vh", HEADER))],
            "order": ["ui02_wire.v", "ui02_panel.sv"], "include_dirs": ["."],
            "defines": {"FIXTURE": 1}, "parameters": {"WIDTH": 8}}


def archive(member, data):
    buffer = io.BytesIO()
    with ZipFile(buffer, "w", compression=ZIP_DEFLATED) as out:
        out.writestr(member, data)
    return encode(buffer.getvalue())


@pytest.mark.parametrize(("name", "data", "code"), [
    ("../../external.v", b"module m; endmodule", "INVALID_PROJECT_PATH"),
    ("put", b"module m; endmodule", "UNSUPPORTED_SOURCE_FILE"),
    ("top.sv", b'`include "absent.vh"\n', "MISSING_SOURCE_DEPENDENCY"),
    ("top.sv", b'`include "/etc/passwd"\n', "INVALID_PROJECT_PATH"),
    ("top.sv", b'initial $readmemh("settings", table);', "UNSUPPORTED_RTL_SYSTEM_TASK"),
    ("top.sv", b'import "DPI-C" function void run();', "UNSUPPORTED_RTL_CONTENT"),
    ("top.sv", b'(* techmap_celltype = "other" *) module m; endmodule', "UNSUPPORTED_RTL_DIRECTIVE"),
    ("top.sv", b"module m; /* verilator lint_off WIDTH */ endmodule", "UNSUPPORTED_RTL_DIRECTIVE"),
    ("top.sv", b'`define DO `include "external.vh"\n`DO', "UNSUPPORTED_RTL_DIRECTIVE"),
    ("top.sv", b" " * (MAX_FILE + 1), "IMPORT_SIZE_LIMIT"),
])
def test_unsafe_inputs_are_rejected(name, data, code):
    with pytest.raises(ProjectImportError, match=code):
        parse_project({"name": "Upload", "top": "m", "archive": archive(name, data)})


def test_zip_links_bad_streams_and_duplicate_logical_paths():
    symlink = ZipInfo("top.sv")
    symlink.create_system = 3
    symlink.external_attr = (stat.S_IFLNK | 0o777) << 16
    with pytest.raises(ProjectImportError, match="UNSAFE_PROJECT_ARCHIVE"):
        parse_project({"name": "Upload", "top": "m", "archive": archive(symlink, b"/etc/passwd")})
    with pytest.raises(ProjectImportError, match="UNSAFE_PROJECT_ARCHIVE"):
        parse_project({"name": "Upload", "top": "m", "archive": encode(b"Bad ZIP")})
    payload = project()
    payload["files"].append({"path": "UI02_PANEL.sv", "data": encode(TOP)})
    with pytest.raises(ProjectImportError, match="DUPLICATE_PROJECT_PATH"):
        parse_project(payload)


def test_zip_subdirectory_and_install_time_settings():
    buffer = io.BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as out:
        out.writestr("rtl/ui02_panel.sv", TOP)
        out.writestr("rtl/ui02_wire.v", HELPER)
        out.writestr("headers/switches.vh", HEADER)
    desired = project()
    desired.pop("files")
    desired.update(archive=encode(buffer.getvalue()), order=["rtl/ui02_wire.v", "rtl/ui02_panel.sv"],
                   target="rtl/ui02_panel.sv", include_dirs=["headers"])
    settings, files = parse_project(desired)
    assert settings["target"] == "rtl/ui02_panel.sv"
    assert settings["include_dirs"] == ["headers"]
    assert files["headers/switches.vh"] == HEADER


def test_registry_restarts_and_revoked_source_is_unavailable(tmp_path):
    registry = ProjectRegistry(tmp_path / "projects", imported_profile)
    record = registry.create(project())
    project_id = record["id"]
    assert Path(registry.profiles()[project_id].manifest).exists()
    assert registry.create(project()) == record
    reopened = ProjectRegistry(registry.root, imported_profile)
    assert reopened.all() == [record]
    assert reopened.profiles()[project_id].digest == registry.profiles()[project_id].digest
    customized = project()
    customized["parameters"]["WIDTH"] = 5
    assert reopened.create(customized)["id"] != project_id
    (registry.root / project_id / "rtl/ui02_panel.sv").write_bytes(TOP + b"\n")
    assert not reopened.profiles()[project_id].unchanged()
    corrupted = ProjectRegistry(registry.root, imported_profile)
    assert project_id not in corrupted.profiles()
    assert any(row.get("error") == "PROJECT_INTEGRITY_ERROR" for row in corrupted.all())


def test_disk_guard_leaves_no_partial_revision(tmp_path, monkeypatch):
    registry = ProjectRegistry(tmp_path / "projects", imported_profile)

    def full(*_args):
        raise DiskReserveError("Test volume full")

    monkeypatch.setattr(DiskReserve, "check", full)
    with pytest.raises(DiskReserveError):
        registry.create(project())
    assert not list(registry.root.iterdir())


def test_imported_job_cannot_switch_provider_or_share_rtl(tmp_path):
    engine = JobEngine({}, ExperimentStore(tmp_path / "experiments.sqlite3"))
    engine.projects = ProjectRegistry(tmp_path / "projects", imported_profile)
    row = engine.projects.create(project())
    request = {"operation": "optimize", "profile": row["id"]}
    assert engine.catalog()[0]["origin"] == "user_import"
    assert engine.provider_catalog()[0]["roles"]["generate"]["provider"] == "deterministic_regions"
    with pytest.raises(ValueError, match="UNEXPECTED_REMOTE_SOURCE_PERMISSION"):
        engine.request({**request, "allow_remote_source": True})
    with pytest.raises(ValueError, match="PROVIDER_SELECTION_UNAVAILABLE"):
        engine.request({**request, "model_provider": "some-cloud"})
    target = engine.projects.root / row["id"] / "rtl/ui02_panel.sv"
    target.write_bytes(b"module invalid; endmodule")
    assert engine.execute(engine.request(request), tmp_path, Event())["error_code"] == "PROFILE_CHANGED"


def test_engine_inspects_optimizes_and_exports_an_imported_revision(tmp_path):
    import json

    engine = JobEngine({}, ExperimentStore(tmp_path / "experiments.sqlite3"))
    engine.projects = ProjectRegistry(tmp_path / "projects", imported_profile)
    profile = engine.projects.create(project())["id"]
    for operation in ("inspect", "optimize"):
        work = tmp_path / operation
        work.mkdir()
        export = {"export_selected": True} if operation == "optimize" else {}
        request = engine.request({"profile": profile, "operation": operation, **export})
        outcome = engine.execute(request, work, Event())
        report = json.loads((work / outcome["result"]["path"]).read_bytes())
        if operation == "inspect":
            assert report["status"] == "PASS"
            assert "hardware_knowledge" in outcome["artifacts"]
        else:
            assert report["status"] == "NO_IMPROVEMENT", report.get("reason")
            assert report["best"]["name"] == "reference"
            candidate = report["trials"][1]
            assert candidate["region_validation"]["status"] == "PASS"
            assert candidate["equivalence"]["status"] == "PASS"
            assert candidate["technology_measurement"]["postmap_verification"]["status"] == "PASS"
            assert candidate["technology_measurement"]["artifact_binding"]["status"] == "PASS"
            assert report["export"]["status"] == "PASS"
            assert report["export"]["reimport"] == "PASS"
