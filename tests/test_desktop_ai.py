from base64 import b64encode
import io
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from zipfile import ZipFile

import pytest

from rtl_engine import desktop_models, local_model
from rtl_engine.design_inspection import structural_summary
from rtl_engine.eda_runner import PROJECT
from rtl_engine.imported_projects import ProjectImportError, parse_project
from rtl_engine.job_service import JobEngine, load_job_profiles
from rtl_engine.provider_policy import ProviderChain, ProviderLimits, UsageLedger


def test_desktop_workflow_is_persistent_local_and_pinned_to_the_submission(tmp_path, monkeypatch):
    monkeypatch.setattr(desktop_models, "discovered_models", dict)
    models = desktop_models.DesktopModels(tmp_path)
    engine = JobEngine(load_job_profiles(PROJECT / "configs/demo_job_profiles.json"), None)
    engine.desktop_models = models
    models.change({"kind": "model", "id": "user", "settings": {"model": "user/coder", "port": 8080, "adapter": "loopback"}})
    workflow = {"roles": {"generate": "user", "analysis": "user"}, "fallback": None, "native_fallback": False,
                "budget": {"calls": 1, "call_seconds": 4}}
    models.change({"kind": "workflow", "id": "user_route", "settings": workflow})
    request = engine.request({"profile": "alu4", "operation": "optimize", "desktop_workflow": "user_route"})
    assert request["allow_remote_source"] is False
    restarted = desktop_models.DesktopModels(tmp_path)
    assert models.listing() == restarted.listing()
    assert models.path.stat().st_mode & 0o777 == 0o600
    with pytest.raises(ValueError, match="UNEXPECTED_REMOTE_SOURCE_PERMISSION"):
        engine.request({"profile": "alu4", "operation": "optimize", "desktop_workflow": "user_route", "allow_remote_source": True})
    with pytest.raises(ValueError, match="UNKNOWN_DESKTOP_MODEL"):
        models.change({"kind": "model", "id": "user", "settings": None})
    models.change({"kind": "workflow", "id": "user_route", "settings": {**workflow, "budget": {"calls": 2}}})
    assert engine.execute(request, tmp_path, Event())["error_code"] == "DESKTOP_WORKFLOW_CHANGED"


def test_borrowed_model_assets_require_the_installation_link(tmp_path, monkeypatch):
    project, home = tmp_path / "package", tmp_path / "prepared"
    (project / ".tools").mkdir(parents=True)
    (home / ".tools").mkdir(parents=True)
    asset = home / ".tools/model.gguf"
    asset.write_bytes(b"GGUF")
    monkeypatch.setattr(local_model, "PROJECT", project)
    (project / ".tools/direct.gguf").symlink_to(asset)
    with pytest.raises(ValueError, match="leaves"):
        local_model.pinned_file(".tools/direct.gguf")
    (project / ".tools/desktop-model-assets").symlink_to(home / ".tools")
    assert local_model.pinned_file(".tools/model.gguf") == asset
    with pytest.raises(ValueError):
        local_model.pinned_file(".tools/../prepared/model.gguf")


def test_project_archive_discovery_orders_packages_and_keeps_inspection_only_controls():
    def zip_body(files, **extra):
        archive = io.BytesIO()
        with ZipFile(archive, "w") as stream:
            for name, text in files.items():
                stream.writestr(name, text)
        return {"name": "Derivative core", "archive": b64encode(archive.getvalue()).decode(), **extra}

    sources = {"rtl/a_top.sv": "module core; import defs::*; localparam int K = defs::W; endmodule",
               "rtl/z_defs.sv": "package defs; localparam int W = 8; endpackage"}
    preview = parse_project(zip_body(sources), preview=True)
    assert preview["order"] == ["rtl/z_defs.sv", "rtl/a_top.sv"]
    settings, _ = parse_project(zip_body(sources))
    assert settings["top"] == "core" and settings["target"] == "rtl/a_top.sv"

    valid = {"top.sv": 'module core; initial $display("boot"); endmodule'}
    assert parse_project(zip_body(valid, inspect_only=True))[0]["inspect_only"]
    with pytest.raises(ProjectImportError, match="UNSUPPORTED_RTL_SYSTEM_TASK"):
        parse_project(zip_body(valid))
    for content, expected in (
        ('module core; initial $readmemh("private", data); endmodule', "UNSUPPORTED_RTL_SYSTEM_TASK"),
        ('module core; import "DPI-C" function void foo(); endmodule', "UNSUPPORTED_RTL_CONTENT"),
        ('(* blackbox *) module core; endmodule', "UNSUPPORTED_RTL_DIRECTIVE"),
    ):
        with pytest.raises(ProjectImportError, match=expected):
            parse_project(zip_body({"top.sv": content}, inspect_only=True))


def test_native_structure_uses_pin_directions_and_preserves_unknown_scope():
    result = structural_summary({"modules": {"top": {"cells": {"ff": {
        "type": "$adff", "connections": {"Q": [3, 4], "D": [1, 2], "CLK": [5], "ARST": [6]},
        "port_directions": {"Q": "output", "D": "input", "CLK": "input", "ARST": "input"}},
        "latch": {"type": "$dlatch", "connections": {"Q": [7]}, "port_directions": {"Q": "output"}},
    }}}})
    assert result["processor_architecture"] == result["cross_module_clock_domains"] == "UNKNOWN"
    row = result["modules"]["top"]
    assert row["register_bits"] == 2 and row["latch_bits"] == 1
    assert row["clock_reset_ports"] == [{"pin": "ARST", "bits": (6,)}, {"pin": "CLK", "bits": (5,)}]


def test_invalid_physical_model_answer_is_rejected():
    from rtl_engine.candidate_providers import Location, ProviderError, ProviderIdentity
    from rtl_engine.execution import ExecutionBudget
    import time

    class Model:
        identity = ProviderIdentity("llama_cpp", Location.LOCAL, "test")

        def advisory(self, *_):
            return {"area_bound": -2}, 0, 0

    chain = ProviderChain((("test", Model(), None),), UsageLedger(ProviderLimits(calls=1)), set(), task="analysis")
    with pytest.raises(ProviderError, match="INVALID_RESPONSE"):
        chain.recommend_settings({}, {"area_bound": ("profile", "measured")}, ExecutionBudget(time.monotonic() + 2, Event()))


def test_studio_advice_fallback_does_not_offer_unmeasured_power(tmp_path, monkeypatch):
    engine = JobEngine(load_job_profiles(PROJECT / "configs/demo_job_profiles.json"), None)
    reference = {"status": "MEASURED", "metrics": {"standard_cell_area_um2": 85, "delay_ns": .6},
                 "timing_limits": {"min_worst_slack_ns": 0, "min_hold_worst_slack_ns": 0, "max_delay_ns": 5},
                 "source_sha256": "a" * 64, "job_id": "1" * 32, "stage": "mapped", "clock": {}}
    monkeypatch.setattr(engine, "baseline", lambda profile, queue: reference)
    value = engine.studio_advice({"profile": "alu4", "goal": "pareto"}, SimpleNamespace(root=tmp_path))
    assert value["origin"] == "MEASURED_FALLBACK" and value["settings"]["mode"] == "pareto"
    assert value["power"] == "NOT_EVALUABLE" and "max_power_mw" not in value["settings"]
