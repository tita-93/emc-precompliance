"""
demo.py
Realistic synthetic scans so you can see the whole flow without equipment:

  conducted : a 400 kHz switching regulator on the mains port (LISN),
              harmonics falling with frequency plus a noise floor.
  radiated  : a board with a 25 MHz clock at 3 m, raw receiver reading in
              dBuV plus a typical antenna factor and cable loss table.
"""
from __future__ import annotations

import math
import random
from typing import List, Tuple

from .data import Factor


def _logspace(f0: float, f1: float, n: int) -> List[float]:
    return [10 ** (math.log10(f0) + i * (math.log10(f1) - math.log10(f0)) / (n - 1)) for i in range(n)]


def _line_shape(f: float, fc: float, width: float) -> float:
    return math.exp(-((f - fc) / width) ** 2)


def conducted_scan(seed: int = 3) -> Tuple[List[float], List[float]]:
    rng = random.Random(seed)
    freqs = _logspace(150e3, 30e6, 3000)
    fsw = 400e3
    out = []
    for f in freqs:
        floor = 22 + 6 * math.exp(-f / 2e6) + rng.gauss(0, 1.2)
        p = 10 ** (floor / 20)
        for n in range(1, 76):
            fn = n * fsw
            if abs(f - fn) < 60e3:
                amp = 55 - 22 * math.log10(n) + (22 if 21e6 < fn < 25e6 else 0)  # switch-node ringing
                p += 10 ** (amp / 20) * _line_shape(f, fn, 9e3)
        out.append(20 * math.log10(p))
    return freqs, out


def lisn_factor() -> Factor:
    return Factor([150e3, 1e6, 10e6, 30e6], [0.4, 0.2, 0.3, 0.6], "LISN + cable")


def radiated_scan(seed: int = 5) -> Tuple[List[float], List[float]]:
    """Raw receiver reading in dBuV (before antenna factor)."""
    rng = random.Random(seed)
    freqs = _logspace(30e6, 1e9, 3000)
    out = []
    for f in freqs:
        p = 10 ** ((8 + rng.gauss(0, 1.5)) / 20)
        for n in range(2, 41):
            fn = n * 25e6
            amp = 31 - 12 * math.log10(n) + (12 if 140e6 < fn < 160e6 else 0)  # cable resonance
            p += 10 ** (amp / 20) * _line_shape(f, fn, 0.6e6)
        out.append(20 * math.log10(p))
    return freqs, out


def antenna_and_cable() -> List[Factor]:
    af = Factor([30e6, 50e6, 100e6, 200e6, 300e6, 500e6, 700e6, 1e9],
                [18, 11, 10, 12, 14, 17, 19, 22], "antenna factor")
    cable = Factor([30e6, 100e6, 300e6, 1e9], [0.8, 1.4, 2.4, 4.3], "cable loss")
    return [af, cable]
