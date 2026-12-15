"""
data.py
Loads spectrum scans and transducer factors.

Scan CSV: a frequency column and a level column.
  * frequency header decides the unit: freq_hz, freq_khz, freq_mhz, freq_ghz
    (plain "freq" or "frequency" is guessed from the values)
  * level in dBuV (default) or dBm (header contains "dbm"; converted with
    +107 dB for a 50 ohm system)

Transducer factor CSV (antenna factor, cable loss, LISN, attenuator,
preamp gain as a negative number): freq column + factor in dB. Factors are
interpolated in log-frequency and ADDED to the reading:
    field strength [dBuV/m] = reading [dBuV] + antenna factor [dB/m] + cable loss [dB]
"""
from __future__ import annotations

import bisect
import csv
import math
from typing import List, Sequence, Tuple

DBM_TO_DBUV_50OHM = 107.0


def _rows(path: str):
    with open(path, newline="", encoding="utf-8-sig") as f:
        sample = f.read(4096)
        f.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        rows = list(csv.reader(f, dialect))
    # skip analyzer header lines until a row with a numeric first cell follows a header
    for i in range(len(rows) - 1):
        try:
            float(rows[i + 1][0])
            float(rows[i + 1][1])
        except (ValueError, IndexError):
            continue
        return [h.strip().lower() for h in rows[i]], rows[i + 1:]
    raise ValueError(f"{path}: no numeric data found")


def _freq_scale(header: str, values: Sequence[float]) -> float:
    if "ghz" in header:
        return 1e9
    if "mhz" in header:
        return 1e6
    if "khz" in header:
        return 1e3
    if "hz" in header:
        return 1.0
    # guess from magnitude: scans start at >= 9 kHz
    return 1.0 if max(values) > 1e5 else 1e6


def load_scan(path: str) -> Tuple[List[float], List[float]]:
    head, rows = _rows(path)
    fcol = next((i for i, h in enumerate(head) if h.startswith("freq")), 0)
    lcol = next((i for i, h in enumerate(head) if i != fcol and
                 any(k in h for k in ("level", "ampl", "dbuv", "dbm", "value", "trace"))), 1)
    raw_f = [float(r[fcol]) for r in rows if len(r) > max(fcol, lcol) and r[fcol].strip()]
    lev = [float(r[lcol]) for r in rows if len(r) > max(fcol, lcol) and r[fcol].strip()]
    scale = _freq_scale(head[fcol], raw_f)
    if "dbm" in head[lcol]:
        lev = [v + DBM_TO_DBUV_50OHM for v in lev]
    pts = sorted(zip([f * scale for f in raw_f], lev))
    return [p[0] for p in pts], [p[1] for p in pts]


class Factor:
    """A transducer factor table, interpolated in log-frequency."""

    def __init__(self, freqs_hz: Sequence[float], db: Sequence[float], name: str = "factor") -> None:
        pts = sorted(zip(freqs_hz, db))
        self.f = [math.log10(p[0]) for p in pts]
        self.v = [p[1] for p in pts]
        self.name = name

    @classmethod
    def from_csv(cls, path: str) -> "Factor":
        head, rows = _rows(path)
        raw = [float(r[0]) for r in rows if r and r[0].strip()]
        vals = [float(r[1]) for r in rows if r and r[0].strip()]
        scale = _freq_scale(head[0], raw)
        return cls([f * scale for f in raw], vals, name=path)

    def __call__(self, f_hz: float) -> float:
        x = math.log10(f_hz)
        if x <= self.f[0]:
            return self.v[0]
        if x >= self.f[-1]:
            return self.v[-1]
        i = bisect.bisect_right(self.f, x)
        t = (x - self.f[i - 1]) / (self.f[i] - self.f[i - 1])
        return self.v[i - 1] + t * (self.v[i] - self.v[i - 1])


def apply_factors(freqs: Sequence[float], levels: Sequence[float], factors: Sequence[Factor]) -> List[float]:
    return [lv + sum(fa(f) for fa in factors) for f, lv in zip(freqs, levels)]
