"""Yosys/ABC mapping and OpenSTA characterization within the existing backend."""
from collections import Counter
import json
import math
from pathlib import Path
import re
import shutil

from .execution import save_json, sha256

MAPPING_RECIPE = """read_liberty -lib inputs/measurement/library.lib
{read_source}hierarchy -check -top {top}
proc
flatten -noscopeinfo
synth -top {top} -noabc
dfflibmap -liberty inputs/measurement/library.lib
abc -liberty inputs/measurement/library.lib -constr inputs/measurement/abc.constr -D {delay_ps}
clean
check -assert
tee -o {output}/stat.json stat -json -liberty inputs/measurement/library.lib
write_json {output}/netlist.json
write_verilog -noattr {output}/netlist.v
"""


def fingerprint(value):
    import hashlib
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def mapped_area(design, statistics, top, library):
    module = design["modules"][top]
    counts = Counter()
    if module.get("memories") or module.get("processes"):
        raise ValueError("Mapped design still contains memories/processes")
    for cell in module.get("cells", {}).values():
        kind = cell["type"]
        if kind not in library["cells"]:
            raise ValueError(f"Unsupported/unmapped technology cell: {kind}")
        pins = library["cells"][kind]["pins"]
        connections = cell.get("connections", {})
        if set(connections) - pins.keys() or any(p not in connections for p, d in pins.items() if d in {"input", "inout"}):
            raise ValueError(f"Incomplete/unrecognized library pin connections: {kind}")
        counts[kind] += 1
    stat = statistics["modules"]["\\" + top]
    if stat["num_cells"] != sum(counts.values()) or dict(counts) != stat["num_cells_by_type"]:
        raise ValueError("Mapped netlist and synthesis statistics disagree")
    area = sum(count * library["cells"][kind]["area_um2"] for kind, count in counts.items())
    # Yosys omits `area` when the mapped design contains no cells. This has
    # exactly zero cell area; STA must still reject it if no timing path exists.
    reported_area = stat.get("area", 0.0 if not counts else None)
    if reported_area is None or not math.isfinite(area) or not math.isclose(area, reported_area, rel_tol=1e-6, abs_tol=1e-5):
        raise ValueError("Liberty cell-area sum disagrees with Yosys area")
    return {"standard_cell_area_um2": area, "technology_cell_count": sum(counts.values()),
            "cells_by_type": dict(sorted(counts.items())), "area_unit": "um2"}


def sta_script(spec, top, output):
    clock = spec.clock
    expected_source = "{}" if clock["port"] is None else "{" + clock["port"] + "}"
    return f'''# Generated post-synthesis STA; no placement, routing or extracted parasitics.
if {{[catch {{
read_liberty inputs/measurement/library.lib
read_verilog {output}/netlist.v
link_design {top}
read_sdc inputs/measurement/constraints.sdc
report_units
set clocks [get_clocks *]
if {{[llength $clocks] != 1}} {{ error "Exactly one explicit timing clock is required" }}
set clock [lindex $clocks 0]
if {{[get_property $clock name] ne "{clock['name']}"}} {{ error "SDC clock name differs from contract" }}
if {{abs([get_property $clock period] - {clock['period_ns']}) > 0.000001}} {{ error "SDC clock period differs from contract" }}
set sources [list]
foreach pin [get_property $clock sources] {{ lappend sources [get_full_name $pin] }}
if {{[lsort $sources] ne [lsort {expected_source}]}} {{ error "SDC virtual/real clock source differs from contract" }}
if {{![check_setup -verbose]}} {{ error "Unconstrained or invalid timing model; see check_setup diagnostics" }}
set paths [find_timing_paths -path_delay max -group_path_count 100000 -endpoint_path_count 1 -sort_by_slack]
if {{[llength $paths] == 0}} {{ error "No constrained setup timing paths" }}
if {{[llength $paths] >= 100000}} {{ error "Path reporting limit reached" }}
set delay -1.0
set worst 1e30
set worst_hold 1e30
set critical_span 0.0
set endpoints [dict create]
set path_file [open {output}/paths.tsv w]
foreach path $paths {{
  set points [get_property $path points]
  set arrival [get_property [lindex $points end] arrival]
  set span [expr {{$arrival - [get_property [lindex $points 0] arrival]}}]
  set slack [get_property $path slack]
  set start [get_full_name [get_property $path startpoint]]
  set endpoint [get_full_name [get_property $path endpoint]]
  dict set endpoints $endpoint 1
  if {{$arrival > $delay}} {{set delay $arrival}}
  if {{$slack < $worst}} {{set worst $slack; set critical_span $span}}
  puts $path_file "$start\t$endpoint\t$arrival\t$slack\t$span"
}}
close $path_file
# Path objects from find_timing_paths must be consumed before the next search.
set hold_paths [find_timing_paths -path_delay min -group_path_count 100000 -endpoint_path_count 1 -sort_by_slack]
if {{[llength $hold_paths] == 0}} {{ error "No constrained hold timing paths" }}
if {{[llength $hold_paths] >= 100000}} {{ error "Path reporting limit reached" }}
foreach path $hold_paths {{
  set slack [get_property $path slack]
  if {{$slack < $worst_hold}} {{set worst_hold $slack}}
}}
report_checks -path_delay max -format full_clock_expanded -group_path_count 10 -digits 6
report_checks -path_delay min -format full_clock_expanded -group_path_count 10 -digits 6
report_worst_slack -max -digits 6
set metrics [open {output}/timing.tsv w]
puts $metrics "delay_ns\t$delay"
puts $metrics "worst_slack_ns\t$worst"
puts $metrics "wns_ns\t[expr {{min(0.0, $worst)}}]"
puts $metrics "hold_worst_slack_ns\t$worst_hold"
puts $metrics "critical_path_delay_ns\t$critical_span"
puts $metrics "setup_path_count\t[llength $paths]"
puts $metrics "hold_path_count\t[llength $hold_paths]"
puts $metrics "constrained_endpoint_count\t[dict size $endpoints]"
close $metrics
}} message options]}} {{
  puts stderr "PPA_ERROR: $message"
  exit 1
}}
puts "PPA_STA_COMPLETED"
exit 0
'''


def timing_metrics(path, paths_file):
    values = {}
    for line in Path(path).read_text().splitlines():
        key, value = line.split("\t")
        if key in values:
            raise ValueError("Duplicate timing metric")
        values[key] = float(value)
    required = {"delay_ns", "worst_slack_ns", "wns_ns", "hold_worst_slack_ns", "critical_path_delay_ns",
                "setup_path_count", "hold_path_count", "constrained_endpoint_count"}
    if set(values) != required or not all(math.isfinite(v) for v in values.values()):
        raise ValueError("Incomplete/non-finite timing metrics")
    for key in ("setup_path_count", "hold_path_count", "constrained_endpoint_count"):
        if values[key] <= 0 or not values[key].is_integer():
            raise ValueError("No valid constrained timing paths/endpoints")
        values[key] = int(values[key])
    if values["delay_ns"] < 0 or values["critical_path_delay_ns"] < -1e-6:
        raise ValueError("Invalid path delay")
    paths = []
    for line in Path(paths_file).read_text().splitlines():
        start, endpoint, arrival, slack, span = line.split("\t")
        paths.append({"startpoint": start, "endpoint": endpoint, "arrival_ns": float(arrival),
                      "slack_ns": float(slack), "path_span_ns": float(span)})
    if len(paths) != values["setup_path_count"]:
        raise ValueError("Path records disagree with timing metrics")
    values.update(critical_path=min(paths, key=lambda p: p["slack_ns"]), setup_paths=paths,
                  delay_definition="maximum reported setup-path data arrival; includes SDC input delay, ideal zero-latency clocks",
                  path_count_definition="one worst max/min path per constrained endpoint per path group; not exhaustive path count")
    return values


class TechnologyMeasurement:
    def __init__(self, runner):
        self.runner = runner
        self.spec = runner.config.measurement
        self.folder = runner.directory / "inputs/measurement"
        self.folder.mkdir(parents=True, exist_ok=True)
        if not self.spec.unchanged():
            raise ValueError("Measurement input changed since configuration validation")
        for source, name in [(self.spec.liberty, "library.lib"), (self.spec.sdc, "constraints.sdc"),
                             (self.spec.technology_path, "technology.json")]:
            shutil.copyfile(source, self.folder / name)
        self.hashes = {"library.lib": self.spec.technology["liberty_sha256"],
                       "constraints.sdc": self.spec.sdc_sha256, "technology.json": self.spec.technology_sha256}
        if not self.unchanged():
            raise ValueError("Measurement snapshot differs from validated input hashes")
        mapping = self.spec.mapping
        (self.folder / "abc.constr").write_text(f"set_driving_cell {mapping['driving_cell']}\nset_load {mapping['load_ff']}\n")
        save_json(self.folder / "contract.json", self.spec.as_dict())
        self.hashes.update({n: sha256(self.folder / n) for n in ("abc.constr", "contract.json")})
        self.output_hashes = {}

    def context(self):
        import shutil as shutil_module
        sta = shutil_module.which("sta", path=self.runner.env["PATH"])
        from .postmap_verification import contract
        return {"backend_schema": 2, "backend_sha256": sha256(Path(__file__)),
                "technology": self.spec.technology, "technology_sha256": self.spec.technology_sha256,
                "liberty_sha256": self.spec.technology["liberty_sha256"], "sdc_sha256": self.spec.sdc_sha256,
                "clock": self.spec.clock, "mapping": self.spec.mapping, "objective": self.spec.objective,
                "recipe": MAPPING_RECIPE, "sta_binary_sha256": sha256(Path(sta)) if sta else None,
                "lint_policy": getattr(self.runner.config, "lint_policy", None),
                "postmap_verification": contract(self.runner.config),
                "measurement_level": "post_synthesis_sta_no_parasitics", "metric": "standard_cell_area_um2"}

    def unchanged(self):
        return (self.spec.unchanged() and all((self.folder / n).is_file() and sha256(self.folder / n) == d for n, d in self.hashes.items())
                and all((self.runner.directory / n).is_file() and sha256(self.runner.directory / n) == d for n,d in getattr(self,'output_hashes',{}).items()))

    def run(self, name, snapshot, ports):
        relative = f"trials/{name}/technology"
        folder = self.runner.directory / relative
        folder.mkdir(parents=True, exist_ok=True)
        result = {"status": "ERROR", "mapping": {"status": "SKIPPED"}, "timing": {"status": "SKIPPED"},
                  "postmap_verification": {"status":"SKIPPED"},
                  "artifact_binding": {"status":"SKIPPED"},
                  "context_sha256": fingerprint(self.context()), "feasible": False}
        phase = "mapping"
        try:
            clock = self.spec.clock["port"]
            if clock is not None and (clock not in ports or ports[clock]["direction"] != "input" or ports[clock]["width"] != 1):
                raise ValueError("Timing clock must be an existing scalar input")
            recipe = MAPPING_RECIPE.format(read_source=self.runner.read_source(snapshot), top=self.runner.config.top,
                                           output=relative, delay_ps=self.spec.mapping["target_delay_ps"])
            (folder / "mapping.ys").write_text(recipe)
            mapping = self.runner.command(["yosys", "-Q", "-T", "-s", f"{relative}/mapping.ys"], f"{relative}/mapping.log", measure_resources=True)
            result["mapping"] = mapping
            if mapping["status"] != "PASS":
                raise ValueError("Technology mapping failed; see raw mapping log")
            for artifact in ('netlist.v','netlist.json','stat.json'):
                self.output_hashes[f'{relative}/{artifact}']=sha256(folder/artifact)
            metrics = mapped_area(json.loads((folder / "netlist.json").read_text()), json.loads((folder / "stat.json").read_text()),
                                  self.runner.config.top, self.spec.liberty_data)
            result["area"] = metrics
            phase = "postmap_verification"
            from .postmap_verification import verify_postmap
            postmap = verify_postmap(self.runner,name,snapshot,ports,relative)
            result["postmap_verification"] = postmap
            changed={n:{'mapping_sha256':self.output_hashes[n],'proof_sha256':d}
                     for n,d in postmap.get('artifact_sha256',{}).items()
                     if n in self.output_hashes and self.output_hashes[n]!=d}
            result['artifact_binding']={'status':'ERROR' if changed else 'PASS','changed_inputs':changed}
            if changed:
                result.update(status='ERROR',reason='Mapped artifacts changed between mapping and proof snapshots',feasible=False)
                save_json(folder/'results.json',result)
                return result
            for n,d in postmap.get('artifact_sha256',{}).items():
                self.output_hashes.setdefault(n,d)
            if postmap['status']!='PASS':
                result.update(status=postmap['status'],reason='Mapped netlist equivalence is not proven',feasible=False)
                save_json(folder/'results.json',result)
                return result
            phase = "timing"
            (folder / "sta.tcl").write_text(sta_script(self.spec, self.runner.config.top, relative))
            timing = self.runner.command(["sta", "-no_init", "-exit", f"{relative}/sta.tcl"], f"{relative}/sta.log", measure_resources=True)
            result["timing"] = timing
            log = Path(timing["log"]).read_text()
            if timing["status"] != "PASS" or "PPA_STA_COMPLETED" not in log or re.search(r"^Error[: ]|PPA_ERROR:", log, re.M):
                raise ValueError("OpenSTA failed or reported incomplete/invalid constraints")
            measured = timing_metrics(folder / "timing.tsv", folder / "paths.tsv")
            result["timing"]["metrics"] = measured
            objective = self.spec.objective
            result.update(status="PASS", feasible=(measured["delay_ns"] <= objective["max_delay_ns"]
                                                   and measured["worst_slack_ns"] >= objective["min_worst_slack_ns"]
                                                   and measured["hold_worst_slack_ns"] >= objective["min_hold_slack_ns"]))
            result["metrics"] = {**metrics, **{k: measured[k] for k in ("delay_ns", "worst_slack_ns", "wns_ns", "hold_worst_slack_ns", "critical_path_delay_ns")}}
            if not self.unchanged():
                raise ValueError("Technology/SDC/netlist/proof inputs changed during measurement")
        except (OSError, ValueError, KeyError) as error:
            result.update(status="ERROR", reason=str(error), feasible=False)
            stage = result[phase]
            stage["process_status"] = stage["status"]
            if stage["status"] == "PASS":
                stage.update(status="ERROR", reason=str(error))
        save_json(folder / "results.json", result)
        return result


def delta(reference, candidate):
    if reference["status"] != "PASS" or candidate["status"] != "PASS" or reference["context_sha256"] != candidate["context_sha256"]:
        raise ValueError("Incompatible or invalid technology measurements")
    result = {}
    for key in ("standard_cell_area_um2", "delay_ns"):
        base, value = reference["metrics"][key], candidate["metrics"][key]
        result[key + "_change_percent"] = 100 * (value - base) / base if base else None
    return result


def candidate_better(candidate, best):
    return (candidate["status"] == "PASS" and candidate["feasible"] and best["status"] == "PASS"
            and candidate["context_sha256"] == best["context_sha256"]
            and candidate["metrics"]["standard_cell_area_um2"] < best["metrics"]["standard_cell_area_um2"] - 1e-9)
