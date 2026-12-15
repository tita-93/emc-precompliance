"""
emcprecheck command line

    emcprecheck gui                                    point-and-click window
    emcprecheck demo                                   conducted + radiated examples
    emcprecheck limits                                 list built-in limit lines and presets
    emcprecheck analyze scan.csv --limits conducted-b --factors lisn.csv --margin 6
    emcprecheck analyze scan.csv --limits radiated-b-3m --factors antenna.csv cable.csv
    emcprecheck capture --resource TCPIP0::192.168.1.70::inst0::INSTR --start 150e3 --stop 30e6 --rbw 9e3 -o scan.csv
"""
from __future__ import annotations

import argparse
import os
import sys

from . import demo
from .analysis import evaluate
from .data import Factor, apply_factors, load_scan
from .limits import LIMITS, PRESETS, get_limits
from .report import write_report


def _print(res, files) -> None:
    for r in res.results:
        m = "n/a" if r.worst_margin != r.worst_margin else f"{r.worst_margin:+.1f} dB at {r.worst_freq_hz/1e6:.3f} MHz"
        print(f"  {r.limit.name:<45} worst margin {m:<28} {r.verdict}")
    print(f"  OVERALL {res.verdict}")
    for f in files:
        print("  saved", f)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="emcprecheck", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("analyze", help="compare a scan CSV with limit lines")
    a.add_argument("scan")
    a.add_argument("--limits", nargs="+", required=True, help="preset, limit key or custom CSV")
    a.add_argument("--factors", nargs="*", default=[], help="transducer factor CSVs, added in dB")
    a.add_argument("--detector", default="PK", help="detector used for the scan (PK, QP, AV)")
    a.add_argument("--margin", type=float, default=6.0, help="pre-compliance safety margin in dB")
    a.add_argument("--peaks", type=int, default=6)
    a.add_argument("--title", default="EMC pre-scan")
    a.add_argument("-o", "--out", default="emc_report")
    sub.add_parser("limits", help="list built-in limit lines")
    sub.add_parser("gui", help="open the point-and-click window")
    d = sub.add_parser("demo", help="run on synthetic example scans")
    d.add_argument("-o", "--out", default="emc_report_demo")
    c = sub.add_parser("capture", help="read a trace from an analyzer over VISA")
    c.add_argument("--resource", required=True)
    c.add_argument("--start", type=float, required=True)
    c.add_argument("--stop", type=float, required=True)
    c.add_argument("--rbw", type=float, required=True)
    c.add_argument("--points", type=int, default=1001)
    c.add_argument("--detector", default="POS")
    c.add_argument("-o", "--out", default="scan.csv")
    args = p.parse_args(argv)

    if args.cmd == "gui":
        from .gui import main as gui_main
        gui_main()
        return 0

    if args.cmd == "limits":
        print("Presets:")
        for k, v in PRESETS.items():
            print(f"  {k:<16} {', '.join(v)}")
        print("Limit lines:")
        for k, l in LIMITS.items():
            print(f"  {k:<24} {l.name} [{l.unit}, {l.f_min/1e6:g}-{l.f_max/1e6:g} MHz]")
        return 0

    if args.cmd == "capture":
        from .capture import capture, save_scan
        f, l = capture(args.resource, args.start, args.stop, args.rbw, args.points, args.detector)
        print("saved", save_scan(args.out, f, l))
        return 0

    if args.cmd == "demo":
        worst = 0
        f, raw = demo.conducted_scan()
        lv = apply_factors(f, raw, [demo.lisn_factor()])
        res = evaluate(f, lv, get_limits(["conducted-b"]), "PK", 6.0)
        print("Conducted emission, mains port, Class B:")
        _print(res, write_report(res, args.out, "conducted_classB",
                                 "Conducted emissions, 400 kHz buck converter (demo)"))
        worst = max(worst, res.verdict != "PASS")
        f, raw = demo.radiated_scan()
        lv = apply_factors(f, raw, demo.antenna_and_cable())
        res = evaluate(f, lv, get_limits(["radiated-b-3m"]), "PK", 6.0)
        print("Radiated emission, 3 m, Class B:")
        _print(res, write_report(res, args.out, "radiated_classB_3m",
                                 "Radiated emissions at 3 m, 25 MHz clock board (demo)"))
        return 0

    freqs, levels = load_scan(args.scan)
    factors = [Factor.from_csv(x) for x in args.factors]
    levels = apply_factors(freqs, levels, factors)
    res = evaluate(freqs, levels, get_limits(args.limits), args.detector, args.margin, args.peaks)
    name = os.path.splitext(os.path.basename(args.scan))[0]
    _print(res, write_report(res, args.out, name, args.title))
    return 0 if res.verdict == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
