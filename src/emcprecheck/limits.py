"""
limits.py
Emission limit lines. Values from CISPR 32 / EN 55032 (multimedia equipment)
and FCC Part 15 Subpart B.

Within a segment the limit is interpolated linearly in log(frequency), which
is how "decreases with the logarithm of the frequency" is defined. At a
boundary between two segments the LOWER limit applies.

VERIFY: pre-compliance use only. Always check the edition of the standard
your product is tested against (and any product family standard) before
relying on these lines. Add your own lines with LimitLine or a CSV file.
"""
from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from typing import Dict, List, Sequence, Tuple

MHz = 1e6
GHz = 1e9

Segment = Tuple[float, float, float, float]  # f_start_hz, f_stop_hz, level_start, level_stop


@dataclass
class LimitLine:
    key: str
    name: str
    unit: str            # dBuV (conducted) or dBuV/m (radiated)
    detector: str        # QP, AV or PK
    segments: Sequence[Segment]

    @property
    def f_min(self) -> float:
        return min(s[0] for s in self.segments)

    @property
    def f_max(self) -> float:
        return max(s[1] for s in self.segments)

    def value(self, f_hz: float) -> float:
        """Limit at f_hz, or NaN outside the line's range."""
        found: List[float] = []
        for f0, f1, l0, l1 in self.segments:
            if f0 <= f_hz <= f1:
                if l0 == l1 or f0 == f1:
                    found.append(min(l0, l1) if f_hz in (f0, f1) and l0 != l1 else l0)
                else:
                    x = (math.log10(f_hz) - math.log10(f0)) / (math.log10(f1) - math.log10(f0))
                    found.append(l0 + x * (l1 - l0))
        return min(found) if found else float("nan")

    def curve(self, n: int = 400) -> Tuple[List[float], List[float]]:
        """Points for plotting, including both sides of every step."""
        fs: List[float] = []
        ls: List[float] = []
        for f0, f1, l0, l1 in self.segments:
            k = max(2, int(n * (math.log10(f1) - math.log10(f0)) /
                           (math.log10(self.f_max) - math.log10(self.f_min))))
            for i in range(k):
                f = 10 ** (math.log10(f0) + i * (math.log10(f1) - math.log10(f0)) / (k - 1))
                fs.append(f)
                ls.append(l0 + (l1 - l0) * i / (k - 1))
        return fs, ls


def _line(key, name, unit, det, segs) -> LimitLine:
    return LimitLine(key, name, unit, det, segs)


LIMITS: Dict[str, LimitLine] = {l.key: l for l in [
    # Conducted, AC mains port, CISPR 32 / EN 55032 (same values in FCC 15.107)
    _line("cispr32-b-cond-qp", "CISPR 32 Class B conducted QP", "dBuV", "QP",
          [(0.15 * MHz, 0.5 * MHz, 66, 56), (0.5 * MHz, 5 * MHz, 56, 56), (5 * MHz, 30 * MHz, 60, 60)]),
    _line("cispr32-b-cond-av", "CISPR 32 Class B conducted AV", "dBuV", "AV",
          [(0.15 * MHz, 0.5 * MHz, 56, 46), (0.5 * MHz, 5 * MHz, 46, 46), (5 * MHz, 30 * MHz, 50, 50)]),
    _line("cispr32-a-cond-qp", "CISPR 32 Class A conducted QP", "dBuV", "QP",
          [(0.15 * MHz, 0.5 * MHz, 79, 79), (0.5 * MHz, 30 * MHz, 73, 73)]),
    _line("cispr32-a-cond-av", "CISPR 32 Class A conducted AV", "dBuV", "AV",
          [(0.15 * MHz, 0.5 * MHz, 66, 66), (0.5 * MHz, 30 * MHz, 60, 60)]),
    # Radiated 30 MHz to 1 GHz, quasi-peak
    _line("cispr32-b-rad-10m-qp", "CISPR 32 Class B radiated 10 m QP", "dBuV/m", "QP",
          [(30 * MHz, 230 * MHz, 30, 30), (230 * MHz, 1 * GHz, 37, 37)]),
    _line("cispr32-b-rad-3m-qp", "CISPR 32 Class B radiated 3 m QP", "dBuV/m", "QP",
          [(30 * MHz, 230 * MHz, 40, 40), (230 * MHz, 1 * GHz, 47, 47)]),
    _line("cispr32-a-rad-10m-qp", "CISPR 32 Class A radiated 10 m QP", "dBuV/m", "QP",
          [(30 * MHz, 230 * MHz, 40, 40), (230 * MHz, 1 * GHz, 47, 47)]),
    _line("cispr32-a-rad-3m-qp", "CISPR 32 Class A radiated 3 m QP", "dBuV/m", "QP",
          [(30 * MHz, 230 * MHz, 50, 50), (230 * MHz, 1 * GHz, 57, 57)]),
    # Radiated above 1 GHz at 3 m
    _line("cispr32-b-rad-3m-av-1g", "CISPR 32 Class B radiated 3 m AV (1-6 GHz)", "dBuV/m", "AV",
          [(1 * GHz, 3 * GHz, 50, 50), (3 * GHz, 6 * GHz, 54, 54)]),
    _line("cispr32-b-rad-3m-pk-1g", "CISPR 32 Class B radiated 3 m PK (1-6 GHz)", "dBuV/m", "PK",
          [(1 * GHz, 3 * GHz, 70, 70), (3 * GHz, 6 * GHz, 74, 74)]),
    # FCC Part 15 Class B radiated at 3 m
    _line("fcc15-b-rad-3m-qp", "FCC Part 15 Class B radiated 3 m QP", "dBuV/m", "QP",
          [(30 * MHz, 88 * MHz, 40, 40), (88 * MHz, 216 * MHz, 43.5, 43.5),
           (216 * MHz, 960 * MHz, 46, 46), (960 * MHz, 1 * GHz, 54, 54)]),
]}

PRESETS = {
    "conducted-b": ["cispr32-b-cond-qp", "cispr32-b-cond-av"],
    "conducted-a": ["cispr32-a-cond-qp", "cispr32-a-cond-av"],
    "radiated-b-3m": ["cispr32-b-rad-3m-qp"],
    "radiated-b-10m": ["cispr32-b-rad-10m-qp"],
    "radiated-a-3m": ["cispr32-a-rad-3m-qp"],
    "radiated-a-10m": ["cispr32-a-rad-10m-qp"],
    "radiated-b-1g": ["cispr32-b-rad-3m-av-1g", "cispr32-b-rad-3m-pk-1g"],
    "fcc-b-3m": ["fcc15-b-rad-3m-qp"],
}


def get_limits(names: Sequence[str]) -> List[LimitLine]:
    out: List[LimitLine] = []
    for n in names:
        if n in PRESETS:
            out += [LIMITS[k] for k in PRESETS[n]]
        elif n in LIMITS:
            out.append(LIMITS[n])
        elif n.lower().endswith(".csv"):
            out.append(load_limit_csv(n))
        else:
            raise KeyError(f"unknown limit '{n}'. Run 'emcprecheck limits' to list them.")
    return out


def load_limit_csv(path: str, name: str = "", unit: str = "dBuV", detector: str = "QP") -> LimitLine:
    """Custom limit: CSV with columns freq_mhz,limit (points joined in log-frequency)."""
    pts: List[Tuple[float, float]] = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            r = {k.strip().lower(): v for k, v in r.items()}
            fk = next(k for k in r if k.startswith("freq"))
            lk = next(k for k in r if k.startswith("lim") or k.startswith("level"))
            scale = 1.0 if "hz" in fk and "mhz" not in fk and "khz" not in fk else (1e3 if "khz" in fk else MHz)
            pts.append((float(r[fk]) * scale, float(r[lk])))
    pts.sort()
    segs = [(pts[i][0], pts[i + 1][0], pts[i][1], pts[i + 1][1]) for i in range(len(pts) - 1)]
    return LimitLine(path, name or path, unit, detector, segs)
