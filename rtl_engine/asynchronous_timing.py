"""Explicit four-phase event model; no async-to-sync reset abstraction."""


TIMING_CONTRACT = {"model": "four_phase_global_clock", "clock_pattern": [0, 0, 1, 1],
                   "data_changes": "stable_clock_only", "reset_assertion": "stable_clock_only",
                   "reset_deassertion": "stable_low_only"}


def is_asynchronous(context):
    return context["reset"]["kind"] == "asynchronous"


def initial_steps(context):
    return context["reset"]["initial_cycles"] * (4 if is_asynchronous(context) else 1)


def harness_body(ports, context):
    clock, reset = context["clock"]["port"], context["reset"]["port"]
    active = context["reset"]["active_level"]
    inputs = [n for n, p in ports.items() if p["direction"] == "input" and n != clock]
    lines = ["reg [1:0] __seq_phase = 0;", "reg [5:0] __seq_initial_ticks = 0;",
             "reg __seq_ready = 0, __seq_past_valid = 0, __seq_released = 0;"]
    for name in inputs:
        lines.append(f"reg [{ports[name]['width']-1}:0] __seq_previous_{name};")
    lines.extend(["always @($global_clock) begin", "  __seq_phase <= __seq_phase + 1;",
                  "  __seq_past_valid <= 1;"])
    lines.extend(f"  __seq_previous_{n} <= {n};" for n in inputs)
    lines.extend(["  if (!__seq_ready) begin",
                  f"    if (__seq_initial_ticks == 6'd{initial_steps(context)-1}) __seq_ready <= 1;",
                  "    else __seq_initial_ticks <= __seq_initial_ticks + 1;", "  end",
                  f"  if (__seq_ready && {reset} != 1'b{active}) __seq_released <= 1;", "end",
                  "always @* begin", f"  assume({clock} == __seq_phase[1]);",
                  f"  if (!__seq_ready) assume({reset} == 1'b{active});",
                  "  if (__seq_past_valid && !__seq_phase[0]) begin"])
    lines.extend(f"    assume({n} == __seq_previous_{n});" for n in inputs)
    lines.extend(["  end", f"  if (__seq_past_valid && __seq_previous_{reset} == 1'b{active} && {reset} != 1'b{active})",
                  "    assume(__seq_phase == 1);"])
    for name, value in sorted(context["environment"]["constant_inputs"].items()):
        lines.append(f"  assume({name} == {ports[name]['width']}'d{value});")
    for name in context["comparison"]["outputs"]:
        lines.append(f"  if (__seq_ready) assert(__seq_gold_{name} == __seq_gate_{name});")
    lines.extend([f"  cover(__seq_ready && {reset} != 1'b{active} && __seq_phase == 3);",
                  f"  cover(__seq_released && __seq_previous_{reset} != 1'b{active} && {reset} == 1'b{active} && __seq_phase == 3);",
                  "end"])
    return lines


def validate_samples(samples, context):
    clock, reset = context["clock"]["port"], context["reset"]["port"]
    active = context["reset"]["active_level"]
    for index, row in enumerate(samples):
        values = row["inputs"]
        if values[clock] != TIMING_CONTRACT["clock_pattern"][index % 4]:
            raise ValueError("Trace violates the declared clock waveform")
        if index:
            previous = samples[index-1]["inputs"]
            if index % 4 in (0, 2) and any(values[n] != previous[n] for n in values if n != clock):
                raise ValueError("Trace changes data/reset at a clock edge")
            if previous[reset] == active and values[reset] != active and index % 4 != 1:
                raise ValueError("Trace releases reset outside the stable-low phase")
