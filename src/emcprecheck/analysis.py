"""
analysis.py
Compares a scan with limit lines and finds the worst emissions.

Margin = limit - measured. Positive = below the limit (good).

Verdict per limit, with a pre-compliance safety margin (default 6 dB,
because a pre-scan setup is less accurate than an accredited lab):
    PASS      worst margin >= safety margin
    MARGINAL  0 <= worst margin < safety margin   (likely to fail at the lab)
    FAIL      worst margin < 0

A peak detector scan compared with QP or AV limits is CONSERVATIVE: peak
is always >= quasi-peak >= average. If peak passes, QP and AV pass too.
If it fails, re-measure the listed peaks with the real detector.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Sequence

from .limits import LimitLine


@dataclass
class Peak:
    freq_hz: float
    level: float
    limit: float
    margin: float
    verdict: str


@dataclass
class LimitResult:
    limit: LimitLine
    worst_margin: float
    worst_freq_hz: float
    verdict: str
    peaks: List[Peak] = field(default_factory=list)


@dataclass
class EmcResult:
    freqs: List[float]
    levels: List[float]
    detector: str
    safety_margin_db: float
    results: List[LimitResult]

    @property
    def verdict(self) -> str:
        order = {"FAIL": 0, "MARGINAL": 1, "PASS": 2, "NO DATA": 3}
        vs = [r.verdict for r in self.results if r.verdict != "NO DATA"]
        return min(vs, key=order.get) if vs else "NO DATA"


def _verdict(margin: float, safety: float) -> str:
    if math.isnan(margin):
        return "NO DATA"
    if margin < 0:
        return "FAIL"
    return "MARGINAL" if margin < safety else "PASS"


def find_peaks(freqs: Sequence[float], levels: Sequence[float], limit: LimitLine,
               count: int = 6, min_separation_decades: float = 0.03,
               safety: float = 6.0) -> List[Peak]:
    """Local maxima, ranked by smallest margin, at least min_separation apart."""
    cands = []
    for i in range(1, len(levels) - 1):
        if levels[i] >= levels[i - 1] and levels[i] >= levels[i + 1]:
            lim = limit.value(freqs[i])
            if not math.isnan(lim):
                cands.append((lim - levels[i], i, lim))
    cands.sort()
    picked: List[Peak] = []
    for margin, i, lim in cands:
        lf = math.log10(freqs[i])
        if all(abs(lf - math.log10(p.freq_hz)) >= min_separation_decades for p in picked):
            picked.append(Peak(freqs[i], levels[i], lim, margin, _verdict(margin, safety)))
        if len(picked) >= count:
            break
    return sorted(picked, key=lambda p: p.freq_hz)


def evaluate(freqs: Sequence[float], levels: Sequence[float], limits: Sequence[LimitLine],
             detector: str = "PK", safety_margin_db: float = 6.0, peaks: int = 6) -> EmcResult:
    out = []
    for lim in limits:
        worst, wf = float("nan"), float("nan")
        for f, lv in zip(freqs, levels):
            l = lim.value(f)
            if not math.isnan(l) and (math.isnan(worst) or l - lv < worst):
                worst, wf = l - lv, f
        out.append(LimitResult(lim, worst, wf, _verdict(worst, safety_margin_db),
                               find_peaks(freqs, levels, lim, peaks, safety=safety_margin_db)))
    return EmcResult(list(freqs), list(levels), detector, safety_margin_db, out)


def summary_rows(res: EmcResult) -> List[Dict]:
    return [{
        "limit": r.limit.name, "detector_limit": r.limit.detector, "scan_detector": res.detector,
        "worst_margin_db": None if math.isnan(r.worst_margin) else round(r.worst_margin, 2),
        "at_mhz": None if math.isnan(r.worst_freq_hz) else round(r.worst_freq_hz / 1e6, 4),
        "safety_margin_db": res.safety_margin_db, "verdict": r.verdict,
    } for r in res.results]


def peak_rows(res: EmcResult) -> List[Dict]:
    rows = []
    for r in res.results:
        for p in r.peaks:
            rows.append({"limit": r.limit.name, "freq_mhz": round(p.freq_hz / 1e6, 4),
                         "level": round(p.level, 2), "limit_value": round(p.limit, 2),
                         "unit": r.limit.unit, "margin_db": round(p.margin, 2), "verdict": p.verdict})
    return rows
