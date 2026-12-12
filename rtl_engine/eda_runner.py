"""Shared EDA commands for explicit source, model and measurement contracts."""
import json
import os
from pathlib import Path
import re

from .equivalence_results import classify_eqy
from .execution import run_command, save_json, sha256
from .hierarchy import build_hierarchy

PROJECT = Path(__file__).resolve().parents[1]
SYNTHESIS_RECIPE = """{read_source}hierarchy -check -top {top}
proc
flatten -noscopeinfo
opt
check -assert
tee -o {output}/intermediate_stat.json stat -json
write_rtlil {output}/intermediate.il
synth -top {top}
check -assert
tee -o {output}/stat.json stat -json
write_verilog -noattr {output}/netlist.v
write_json {output}/netlist.json
"""


def tool_environment():
    env = dict(os.environ)
    suite = PROJECT / ".tools/oss-cad-suite/bin"
    if suite.is_dir():
        env["PATH"] = str(suite) + os.pathsep + env.get("PATH", "")
    sta = PROJECT / ".tools/opensta/bin"
    if sta.is_dir():
        env["PATH"] = str(sta) + os.pathsep + env.get("PATH", "")
    return env


def parse_eval_outputs(text, ports, outputs):
    """Yosys prints 32-bit constants as decimal and other widths as bit vectors."""
    result = {}
    for name, token in re.findall(r"^Eval result: \\([A-Za-z_][A-Za-z0-9_]*) = (.+)\.$", text, re.M):
        if name not in outputs or name in result:
            raise ValueError("Unexpected or duplicate eval output")
        width = ports[name]["width"]
        binary = re.fullmatch(r"(\d+)'([01]+)", token)
        if binary:
            if int(binary.group(1)) != width or len(binary.group(2)) != width:
                raise ValueError("Eval output width differs from elaborated port width")
            result[name] = int(binary.group(2), 2)
        elif re.fullmatch(r"-?\d+", token):
            value = int(token)
            if not -(1 << (width - 1)) <= value < (1 << width):
                raise ValueError("Decimal eval output is outside declared width")
            result[name] = value & ((1 << width) - 1)
        else:
            raise ValueError("Unknown or unsupported eval constant")
    if set(result) != set(outputs):
        raise ValueError("Missing eval output")
    return result


class EDARunner:
    def __init__(self, config, directory, *, env=None):
        self.config = config
        self.directory = Path(directory)
        self.env = tool_environment() if env is None else env

    def command(self, arguments, relative_log, timeout=None, *, measure_resources=False):
        return run_command(arguments, self.directory, self.directory / relative_log,
                           self.config.timeout_seconds if timeout is None else timeout, env=self.env,
                           measure_resources=measure_resources or getattr(self.config, "measurement", None) is not None)

    def parameters(self, snapshot=None):
        return "".join(f"chparam -set {name} {value} {self.config.top}\n"
                       for name, value in sorted(self.parameters_for(snapshot).items()))

    def parameters_for(self, snapshot):
        return self.config.parameters

    def read_source(self, snapshot):
        includes = " ".join("-I" + p for p in snapshot.include_directories())
        defines = " ".join("-D" + key + ("=" + str(value) if value is not None else "")
                           for key, value in sorted(snapshot.sources.defines.items()))
        files = " ".join(snapshot.compiled_files())
        if self.config.frontend == "slang":
            parameters = " ".join(f"-G{key}={value}" for key, value in sorted(self.parameters_for(snapshot).items()))
            return ("plugin -i slang\n"
                    f"read_slang --top {self.config.top} --keep-hierarchy --single-unit {parameters} {includes} {defines} {files}\n")
        return f"read_verilog -sv {includes} {defines} {files}\n" + self.parameters(snapshot)

    def check_top_parameters(self, snapshot):
        """Check Slang actually applied every override on lint-free import paths."""
        parameters = self.parameters_for(snapshot)
        if self.config.frontend != "slang" or not parameters:
            return {"status": "NOT_RUN"}
        output = "top-parameters.json"
        top = self.config.top
        args = ["slang", "--top", top, "--single-unit", "--ast-json", output,
                "--ast-json-source-info", "--ast-json-scope", top]
        args += [f"-G{name}={value}" for name, value in sorted(parameters.items())]
        args += ["-I" + item for item in snapshot.include_directories()]
        args += ["-D" + name + ("=" + str(value) if value is not None else "")
                 for name, value in sorted(snapshot.sources.defines.items())]
        result = self.command(args + snapshot.compiled_files(), "top-parameters.log")
        if result["status"] != "PASS":
            return {**result, "reason": "Slang parameter elaboration failed; see raw log"}
        native = self.directory / output
        ast = json.loads(native.read_text())
        if ast.get("kind") != "Instance" or ast.get("name") != top:
            return {**result, "status": "ERROR", "reason": "Slang parameter probe did not return the requested top"}
        applied = {node["name"]: node.get("value") for node in ast["body"]["members"]
                   if node.get("kind") == "Parameter" and not node.get("isLocal")
                   and node.get("initializer", {}).get("source_file_start") == "<command-line>"}
        missing = sorted(parameters.keys() - applied.keys())
        result.update(applied=applied, ast_sha256=sha256(native))
        if missing:
            result.update(status="ERROR", reason="Unapplied top parameter overrides: " + ", ".join(missing))
        return result

    def inspect_tools(self):
        commands = {"yosys": ["yosys", "-V"], "verilator": ["verilator", "--version"],
                    "eqy": ["eqy", "--version"], "abc": ["yosys-abc", "-c", "version"],
                    "make": ["make", "--version"]}
        if getattr(self.config, "measurement", None) is not None:
            commands["sta"] = ["sta", "-version"]
            commands["sby"] = ["sby", "--version"]
            commands["bitwuzla"] = ["bitwuzla", "--version"]
        results = {}
        for name, command in commands.items():
            result = self.command(command, f"tools/{name}.log", 15)
            result["version"] = Path(result["log"]).read_text().strip()
            results[name] = result
        if self.config.frontend == "slang":
            result = self.command(["yosys", "-Q", "-T", "-m", "slang", "-p", "help read_slang"], "tools/frontend.log", 15)
            plugin = PROJECT / ".tools/oss-cad-suite/share/yosys/plugins/slang.so"
            active_yosys = results["yosys"].get("executable")
            bundled_yosys = PROJECT / ".tools/oss-cad-suite/bin/yosys"
            if active_yosys and Path(active_yosys).resolve() == bundled_yosys.resolve() and plugin.is_file():
                result["plugin_sha256"] = sha256(plugin)
            result["version"] = "read_slang; " + result.get("plugin_sha256", "plugin checksum unavailable")
            results["frontend"] = result
        result = {"status": "PASS" if all(r["status"] == "PASS" for r in results.values()) else "ERROR",
                  "tools": results}
        install = PROJECT / "artifacts/environment/toolchain_installation.json"
        if install.exists():
            result["toolchain_installation"] = json.loads(install.read_text())
        save_json(self.directory / "tool_versions.json", result)
        return result

    def technology_backend(self):
        if not hasattr(self, "_technology_backend"):
            from .technology_measurement import TechnologyMeasurement
            self._technology_backend = TechnologyMeasurement(self)
        return self._technology_backend

    def verify_native_models(self, models, mode, **options):
        """Verify explicit native JSON models; RTL-origin acceptance stays with caller."""
        from .native_formal import run_native_formal
        return run_native_formal(self, models, mode, **options)

    def prepare_native_model(self, snapshot, **options):
        from .native_preparation import prepare_native_model
        return prepare_native_model(self, snapshot, **options)

    def qualify_native_model(self, prepared, snapshot, **options):
        from .native_preparation import qualify_native_model
        return qualify_native_model(self, prepared, snapshot, **options)

    def measure_technology(self, name, snapshot, ports):
        return self.technology_backend().run(name, snapshot, ports)

    def lint(self, name, snapshot):
        command = ["verilator", "--lint-only", "--top-module", self.config.top, "-Wall", "-Wno-fatal"]
        command.extend(f"-G{key}={value}" for key, value in sorted(self.parameters_for(snapshot).items()))
        command.extend("-I" + p for p in snapshot.include_directories())
        command.extend("-D" + key + ("=" + str(value) if value is not None else "")
                       for key, value in sorted(snapshot.sources.defines.items()))
        command.extend(snapshot.compiled_files())
        result = self.command(command, f"trials/{name}/lint.log")
        from .lint_policy import classify_lint
        return classify_lint(result, Path(result["log"]).read_text(), snapshot, getattr(self.config, "lint_policy", None))

    def analyze(self, name, snapshot):
        output = f"trials/{name}/analysis.json"
        hierarchy_path = f"trials/{name}/hierarchy.raw.json"
        recipe = (self.read_source(snapshot) + f"hierarchy -check -top {self.config.top}\nproc\nwrite_json {hierarchy_path}\n"
                  f"prep -top {self.config.top} -flatten\n"
                  f"check -assert\nwrite_json {output}\n")
        script = self.directory / f"trials/{name}/analysis.ys"
        script.parent.mkdir(parents=True, exist_ok=True)
        script.write_text(recipe)
        result = self.command(["yosys", "-Q", "-T", "-s", script.relative_to(self.directory)], f"trials/{name}/analysis.log")
        if result["status"] == "PASS":
            hierarchy = build_hierarchy(json.loads((self.directory / hierarchy_path).read_text()), self.config.top,
                                        top_parameters=self.parameters_for(snapshot))
            save_json(self.directory / f"trials/{name}/hierarchy.json", hierarchy)
            result["hierarchy"] = {"path": str(self.directory / f"trials/{name}/hierarchy.json"),
                                   "instance_count": hierarchy["instance_count"],
                                   "module_definition_count": hierarchy["module_definition_count"],
                                   "max_instance_depth": hierarchy["max_instance_depth"]}
            design = json.loads((self.directory / output).read_text())["modules"][self.config.top]
            state = [c["type"] for c in design.get("cells", {}).values()
                     if re.search(r"DFF|LATCH|\$FF|\$SR|\$MEM|\$ANYSEQ|\$ANYCONST", c["type"].upper())]
            if state or design.get("memories"):
                return {**result, "status": "ERROR", "reason": f"State/memory outside combinational scope: {state}"}
            ports = {port: {"direction": p["direction"], "width": len(p["bits"]), "signed": p.get("signed", 0)}
                     for port, p in design["ports"].items()}
            if not ports or not any(p["direction"] == "output" for p in ports.values()):
                return {**result, "status": "ERROR", "reason": "No observable output ports"}
            if any(p["direction"] not in {"input", "output"} for p in ports.values()):
                return {**result, "status": "ERROR", "reason": "Inout ports are outside initial scope"}
            result["ports"] = ports
        return result

    def equivalent(self, name, reference, candidate, *, top_ports=None):
        workdir = f"trials/{name}/eqy"
        config = self.directory / f"trials/{name}/equivalence.eqy"
        flatten = " -flatten" if top_ports is not None else ""
        match = ""
        if top_ports is not None:
            from .configuration import identifier
            match = f"[match {self.config.top}]\nnodefault\n" + "".join(
                f"gold-match {identifier(port, 'proof port')}\n" for port in sorted(top_ports))
        config.write_text(f"[gold]\n{self.read_source(reference)}prep -top {self.config.top}{flatten}\n\n"
                          f"[gate]\n{self.read_source(candidate)}prep -top {self.config.top}{flatten}\n\n"
                          f"{match}[strategy simple]\nuse sat\ndepth {self.config.formal_depth}\n")
        result = self.command(["eqy", "-d", workdir, config.relative_to(self.directory)], f"trials/{name}/equivalence.log")
        result.update(classify_eqy(self.directory / workdir, result["returncode"], timed_out=result["status"] == "TIMEOUT"))
        result.update(workdir=str(self.directory / workdir), config_sha256=sha256(config))
        if top_ports is not None and result["status"] in ("PASS", "FAIL"):
            matching = self.directory / workdir / "matched.ids"
            actual = {tuple(line.split()) for line in matching.read_text().splitlines()
                      if line.strip() and not line.startswith("#")} if matching.is_file() else set()
            if actual != {(self.config.top, name, name) for name in top_ports}:
                result.update(status="ERROR", reason="EQY did not use the declared top-port matches")
            else:
                result["match_file_sha256"] = sha256(matching)
        return result

    def synthesize(self, name, snapshot):
        output = f"trials/{name}/synthesis"
        directory = self.directory / output
        directory.mkdir(parents=True, exist_ok=True)
        script = directory / "synthesis.ys"
        script.write_text(SYNTHESIS_RECIPE.format(read_source=self.read_source(snapshot), top=self.config.top, output=output))
        result = self.command(["yosys", "-Q", "-T", "-s", script.relative_to(self.directory)], f"{output}/yosys.log")
        if result["status"] == "PASS":
            module = json.loads((directory / "stat.json").read_text())["modules"]["\\" + self.config.top]
            count, types = module["num_cells"], module["num_cells_by_type"]
            if sum(types.values()) != count:
                return {**result, "status": "ERROR", "reason": "Inconsistent synthesis cell counts"}
            result["metrics"] = {"cell_count": count, "cells_by_type": types, "measurement": "generic_logic_cells"}
        return result

    def replay(self, name, reference, candidate, ports, equivalence):
        """Replay a complete primary-input witness through both original RTL snapshots."""
        trace = Path(equivalence["workdir"]) / equivalence["counterexamples"][0]
        names, widths, values = {}, {}, {}
        for line in trace.read_text().splitlines():
            words = line.split()
            if line.startswith("$var"):
                names[words[3]] = words[4].lstrip("\\")
                widths[words[3]] = int(words[2])
            elif line.startswith("b") and len(words) == 2:
                values[words[1]] = int(words[0][1:], 2) if set(words[0][1:]) <= {"0", "1"} else None
            elif line and line[0] in "01" and line[1:] in names:
                values[line[1:]] = int(line[0])
            elif line and line[0] in "xXzZ" and line[1:] in names:
                values[line[1:]] = None
        signals = {names[key]: (widths[key], value) for key, value in values.items() if key in names}
        inputs, witness_sources = {}, {}
        for port, info in ports.items():
            if info["direction"] != "input":
                continue
            direct = signals.get("__pi_" + port)
            gold, gate = signals.get("gold." + port), signals.get("gate." + port)
            if direct is not None:
                inputs[port] = direct[1] if direct[0] == info["width"] else None
                witness_sources[port] = "complete_primary_input"
            elif (gold is not None and gate is not None and gold == gate
                  and gold[0] == info["width"] and gold[1] is not None):
                # EQY may slice a PI for a partition while also dumping complete
                # gold/gate port vectors. These are only candidate input values;
                # the original RTL replay below must confirm the global mismatch.
                inputs[port] = gold[1]
                witness_sources[port] = "matching_complete_gold_gate_port_vectors"
            else:
                inputs[port] = None
        if any(value is None for value in inputs.values()):
            return {"status": "UNKNOWN", "reason": "Partition trace does not expose every primary input; replay not established", "trace": str(trace)}
        if any(not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", p) for p in ports):
            return {"status": "ERROR", "reason": "Escaped port identifiers are outside replay scope"}
        settings = " ".join(f"-set {port} {ports[port]['width']}'d{value}" for port, value in sorted(inputs.items()))
        outputs = sorted(p for p, info in ports.items() if info["direction"] == "output")
        show = " ".join(f"-show {p}" for p in outputs)
        observed = {}
        for role, snapshot in [("reference", reference), ("candidate", candidate)]:
            recipe = (self.read_source(snapshot) + f"prep -top {self.config.top} -flatten\n"
                      f"eval {settings} {show}\n")
            script = self.directory / f"trials/{name}/replay_{role}.ys"
            script.write_text(recipe)
            result = self.command(["yosys", "-Q", "-T", "-s", script.relative_to(self.directory)], f"trials/{name}/replay_{role}.log")
            try:
                observed[role] = parse_eval_outputs(Path(result["log"]).read_text(), ports, outputs)
            except ValueError as error:
                return {"status": "ERROR", "reason": str(error), "trace": str(trace)}
            if result["status"] != "PASS":
                return {"status": "ERROR", "reason": "RTL replay output could not be evaluated", "trace": str(trace)}
        mismatches = [p for p in outputs if observed["reference"][p] != observed["candidate"][p]]
        result = {"status": "PASS" if mismatches else "UNKNOWN", "inputs": inputs, "outputs": observed,
                  "mismatched_outputs": mismatches, "trace": str(trace), "input_vector_sources": witness_sources}
        save_json(self.directory / f"trials/{name}/counterexample.json", result)
        return result
