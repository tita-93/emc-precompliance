"""Capture a conducted scan from a spectrum analyzer and check it against Class B."""
from emcprecheck import Factor, apply_factors, evaluate, get_limits, write_report
from emcprecheck.capture import capture, save_scan

# ---------------------------------------------------------------------------
# CONNECTION: keep ONE line active, comment out the others with #
RESOURCE = "TCPIP0::192.168.1.70::inst0::INSTR"             # Ethernet (VXI-11)
# RESOURCE = "TCPIP0::192.168.1.70::hislip0::INSTR"         # Ethernet (HiSLIP)
# RESOURCE = "TCPIP0::192.168.1.70::5025::SOCKET"           # Ethernet (socket)
# RESOURCE = "USB0::0x2A8D::0x0D0B::MY12345678::INSTR"      # USB
# ---------------------------------------------------------------------------

freqs, levels = capture(RESOURCE, start_hz=150e3, stop_hz=30e6, rbw_hz=9e3, points=4001, detector="POS")
save_scan("my_scan.csv", freqs, levels)

levels = apply_factors(freqs, levels, [Factor.from_csv("lisn_factor.csv")])
result = evaluate(freqs, levels, get_limits(["conducted-b"]), detector="PK", safety_margin_db=6)
print(result.verdict, write_report(result, "report", "my_product", "Conducted emissions, my product"))
