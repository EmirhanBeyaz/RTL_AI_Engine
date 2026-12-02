"""Real Yosys constant formats must not invalidate or fabricate a replay."""
import pytest

from rtl_engine.eda_runner import parse_eval_outputs


@pytest.mark.parametrize("token,width,expected", [
    ("4'0101", 4, 5),
    ("65536", 32, 65536),
    ("-1", 32, 2**32 - 1),
    ("64'" + "0" * 63 + "1", 64, 1),
])
def test_binary_and_decimal_eval_formats(token, width, expected):
    log = "Eval result: \\y = " + token + ".\n"
    assert parse_eval_outputs(log, {"y": {"width": width}}, ["y"]) == {"y": expected}


@pytest.mark.parametrize("token,width", [
    ("4'0x01", 4), ("3'101", 4), ("garbage", 4), ("4294967296", 32),
])
def test_invalid_or_unknown_eval_value_is_rejected(token, width):
    with pytest.raises(ValueError):
        parse_eval_outputs("Eval result: \\y = " + token + ".\n", {"y": {"width": width}}, ["y"])


def test_missing_eval_output_is_rejected():
    with pytest.raises(ValueError, match="Missing"):
        parse_eval_outputs("", {"y": {"width": 4}}, ["y"])


def test_duplicate_eval_output_is_rejected():
    with pytest.raises(ValueError, match="duplicate"):
        parse_eval_outputs("Eval result: \\y = 4'0000.\n" * 2, {"y": {"width": 4}}, ["y"])
