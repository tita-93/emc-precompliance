import math
import os

import pytest

from emcprecheck import LIMITS, Factor, apply_factors, evaluate, get_limits, load_scan
from emcprecheck.cli import main
from emcprecheck.limits import load_limit_csv

EX = os.path.join(os.path.dirname(__file__), "..", "examples")


def test_class_b_conducted_values():
    qp, av = LIMITS["cispr32-b-cond-qp"], LIMITS["cispr32-b-cond-av"]
    assert qp.value(150e3) == pytest.approx(66)
    assert qp.value(500e3) == pytest.approx(56)
    # log-frequency interpolation: geometric middle of 150 k..500 k is half way
    assert qp.value(math.sqrt(150e3 * 500e3)) == pytest.approx(61)
    assert qp.value(5e6) == pytest.approx(56)  # lower limit at the boundary
    assert qp.value(10e6) == pytest.approx(60)
    assert av.value(1e6) == pytest.approx(46)
    assert math.isnan(qp.value(50e6))


def test_radiated_and_presets():
    l = get_limits(["radiated-b-10m"])[0]
    assert l.value(100e6) == 30 and l.value(500e6) == 37
    assert get_limits(["radiated-b-3m"])[0].value(100e6) == 40
    assert len(get_limits(["conducted-b"])) == 2
    with pytest.raises(KeyError):
        get_limits(["nope"])


def test_factor_interpolation():
    fa = Factor([10e6, 100e6], [10.0, 20.0])
    assert fa(math.sqrt(10e6 * 100e6)) == pytest.approx(15.0)
    assert fa(1e6) == 10.0 and fa(1e9) == 20.0
    assert apply_factors([10e6], [30.0], [fa, fa]) == [50.0]


def test_verdicts():
    lim = get_limits(["cispr32-b-cond-av"])
    f = [1e6, 1.1e6, 1.2e6]
    assert evaluate(f, [30, 35, 30], lim).results[0].verdict == "PASS"  # 11 dB margin
    assert evaluate(f, [30, 42, 30], lim).results[0].verdict == "MARGINAL"  # 4 dB margin
    r = evaluate(f, [30, 48, 30], lim)
    assert r.results[0].verdict == "FAIL" and r.verdict == "FAIL"
    assert r.results[0].peaks[0].freq_hz == 1.1e6


def test_load_example_files_and_custom_limit():
    f, l = load_scan(os.path.join(EX, "conducted_scan.csv"))
    assert f[0] == pytest.approx(150e3) and f[-1] == pytest.approx(30e6)
    cl = load_limit_csv(os.path.join(EX, "my_limit.csv"))
    assert cl.value(150e3) == pytest.approx(70) and cl.value(10e6) == pytest.approx(60)


def test_dbm_scan(tmp_path):
    p = tmp_path / "s.csv"
    p.write_text("Freq_Hz,Level_dBm\n1000000,-60\n2000000,-70\n")
    f, l = load_scan(str(p))
    assert f == [1e6, 2e6] and l == [47.0, 37.0]


def test_cli_analyze(tmp_path):
    code = main(["analyze", os.path.join(EX, "radiated_scan_raw.csv"), "--limits", "radiated-b-3m",
                 "--factors", os.path.join(EX, "antenna_factor.csv"), os.path.join(EX, "cable_loss.csv"),
                 "-o", str(tmp_path)])
    assert code == 1  # the example board fails at 150 MHz
    assert (tmp_path / "radiated_scan_raw.html").exists()


def test_safe_cell():
    from emcprecheck.safe import safe_cell
    assert safe_cell("=1+1") == "'=1+1" and safe_cell("@cmd") == "'@cmd"
    assert safe_cell("Class B") == "Class B" and safe_cell(-3.5) == -3.5
