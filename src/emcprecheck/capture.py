"""
capture.py
Reads a trace from a spectrum analyzer or EMI receiver over VISA and saves
it as a scan CSV that `emcprecheck analyze` understands.

    CONNECTION OPTIONS (pick ONE, comment out the others)
    RESOURCE = "TCPIP0::192.168.1.70::inst0::INSTR"       # Ethernet (VXI-11)
    # RESOURCE = "TCPIP0::192.168.1.70::hislip0::INSTR"   # Ethernet (HiSLIP)
    # RESOURCE = "TCPIP0::192.168.1.70::5025::SOCKET"     # Ethernet (socket)
    # RESOURCE = "USB0::0x2A8D::0x0D0B::MY12345678::INSTR" # USB

VERIFY: the commands below are the common SCPI set used by Keysight (X-series,
N9320), Rohde & Schwarz (FPC, FPL, FSV) and Rigol (DSA) analyzers. Detector
names and trace commands vary by model. The command strings are in the SCPI
dict, so adapt them to your programming manual without touching the code.
"""
from __future__ import annotations

import csv
from typing import Dict, List, Tuple

SCPI: Dict[str, str] = {
    "start": ":SENS:FREQ:STAR {f}",
    "stop": ":SENS:FREQ:STOP {f}",
    "rbw": ":SENS:BAND:RES {rbw}",
    "points": ":SENS:SWE:POIN {n}",
    "points?": ":SENS:SWE:POIN?",
    "detector": ":SENS:DET {det}",          # POS (peak), AVER, QPE (if supported)
    "unit": ":UNIT:POW DBUV",
    "single": ":INIT:CONT OFF;:INIT:IMM;*OPC?",
    "format": ":FORM:DATA ASC",
    "trace?": ":TRAC:DATA? TRACE1",
}


def capture(resource: str, start_hz: float, stop_hz: float, rbw_hz: float, points: int = 1001,
            detector: str = "POS", timeout_ms: int = 60000) -> Tuple[List[float], List[float]]:
    import pyvisa
    rm = pyvisa.ResourceManager()
    inst = rm.open_resource(resource)
    inst.timeout = timeout_ms
    inst.read_termination = inst.write_termination = "\n"
    try:
        for key, kw in (("start", {"f": start_hz}), ("stop", {"f": stop_hz}), ("rbw", {"rbw": rbw_hz}),
                        ("points", {"n": points}), ("detector", {"det": detector}), ("unit", {}),
                        ("format", {})):
            inst.write(SCPI[key].format(**kw))
        inst.query(SCPI["single"])
        n = int(float(inst.query(SCPI["points?"])))
        levels = [float(x) for x in inst.query(SCPI["trace?"]).split(",") if x.strip()]
        n = min(n, len(levels))
        freqs = [start_hz + i * (stop_hz - start_hz) / (n - 1) for i in range(n)]
        return freqs, levels[:n]
    finally:
        inst.close()
        rm.close()


def save_scan(path: str, freqs: List[float], levels: List[float]) -> str:
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["freq_hz", "level_dbuv"])
        w.writerows(zip(freqs, levels))
    return path
