"""Conservative input policy for generated combinational module replacements."""
import re

from .candidate_providers import MAX_RTL_BYTES

COMMENTS = re.compile(r"//[^\n]*|/\*.*?\*/", re.S)
COMMENT_DIRECTIVE = re.compile(
    r"^\s*\*?\s*(?:synopsys|synthesis|verilator|yosys|slang|cadence|pragma)\b|"
    r"\b(?:translate_off|translate_on|full_case|parallel_case)\b", re.I)
FORBIDDEN = re.compile(
    r"\b(?:macromodule|primitive|package|interface|program|config|checker|bind|extern|"
    r"initial|final|always_ff|always_latch|force|release|deassign|specify|"
    r"assert|assume|restrict|cover|expect|property|sequence|rand|randc|class|"
    r"alias|defparam|export|global|clocking|timeunit|timeprecision|task|casex|casez)\b")
UNKNOWN = re.compile(r"'\s*(?:[xz?]\b|s?[bodh]\s*[0-9a-f_xz?]*[xz?])", re.I)


def module_text(rtl, target, *, untrusted, allow_declared_directives=False):
    if not isinstance(rtl, str) or not rtl or len(rtl.encode("utf-8")) > MAX_RTL_BYTES:
        raise ValueError("RTL must be nonempty UTF-8 and at most 1 MiB")
    if untrusted and any(COMMENT_DIRECTIVE.search(line) for comment in COMMENTS.finditer(rtl)
                         for line in comment[0][2:].splitlines()):
        raise ValueError("Tool-directed comments are outside candidate scope")
    body = COMMENTS.sub(" ", rtl)
    if allow_declared_directives:
        # Imports validated the literal, snapshot-bound includes before registration.
        body = re.sub(r"(?m)^[ \t]*`(?:include|timescale|default_nettype)[ \t]+[^\n]*$", "", body)
    body = body.strip()
    if (not re.match(r"module\s+" + re.escape(target) + r"\b", body)
            or len(re.findall(r"\bmodule\b", body)) != 1
            or len(re.findall(r"\bendmodule\b", body)) != 1
            or not re.search(r"\bendmodule(?:\s*:\s*" + re.escape(target) + r")?\s*$", body)):
        raise ValueError("Target file must contain exactly the selected top module")
    if untrusted:
        # Plain source only. Includes, escaped identifiers, strings, delays,
        # hierarchical names and vendor directives have no role in this profile.
        tokens = re.sub(r"\$(?:signed|unsigned|bits|clog2)\b", "", body)
        tokens = re.sub(r"#\s*\(", "(", tokens)
        if (re.search(r"[^\x20-\x7e\t\r\n]", body)
                or re.search(r'[`"\\$#.]|\(\*|/\*|\*/', tokens)
                or FORBIDDEN.search(tokens) or UNKNOWN.search(tokens)):
            raise ValueError("Unsupported syntax in generated combinational RTL")
