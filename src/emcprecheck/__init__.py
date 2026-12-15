"""emcprecheck: EMC pre-compliance scans vs CISPR 32 / EN 55032 / FCC limit lines."""
from .analysis import EmcResult, evaluate
from .data import Factor, apply_factors, load_scan
from .limits import LIMITS, PRESETS, LimitLine, get_limits
from .report import write_report

__version__ = "0.1.0"
