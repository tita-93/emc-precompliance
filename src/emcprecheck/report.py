"""Plot, CSV, Excel and a self-contained HTML report for an EMC pre-scan."""
from __future__ import annotations

import base64
import csv
import html
import io
import os
from datetime import datetime
from typing import Dict, List, Optional

from .analysis import EmcResult, peak_rows, summary_rows
from .safe import safe_dict, safe_row

VCOLOR = {"PASS": "#2e7d32", "MARGINAL": "#ef6c00", "FAIL": "#c62828", "NO DATA": "#757575"}
VFILL = {"PASS": "C8E6C9", "MARGINAL": "FFE0B2", "FAIL": "FFCDD2"}
LINE_COLORS = ["#c62828", "#6a1b9a", "#00838f", "#5d4037"]


def plot(res: EmcResult, path: Optional[str], title: str, unit: str):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.ticker import FuncFormatter
    except ImportError:
        return None
    fig, ax = plt.subplots(figsize=(11, 5.6))
    f_mhz = [f / 1e6 for f in res.freqs]
    ax.plot(f_mhz, res.levels, color="#1565c0", lw=0.8, label=f"scan ({res.detector})")
    for i, r in enumerate(res.results):
        fs, ls = r.limit.curve()
        c = LINE_COLORS[i % len(LINE_COLORS)]
        ax.plot([f / 1e6 for f in fs], ls, color=c, lw=1.8, label=r.limit.name)
        ax.plot([f / 1e6 for f in fs], [l - res.safety_margin_db for l in ls], color=c, lw=0.8,
                ls="--", alpha=0.6)
    # one marker per peak frequency, labelled with its worst margin over all limits
    worst = {}
    for r in res.results:
        for p in r.peaks:
            k = round(p.freq_hz, -3)
            if k not in worst or p.margin < worst[k].margin:
                worst[k] = p
    for p in sorted(worst.values(), key=lambda p: p.freq_hz):
        col = VCOLOR[p.verdict]
        ax.plot(p.freq_hz / 1e6, p.level, "v", color=col, ms=7, zorder=5)
        ax.annotate(f"{p.freq_hz/1e6:.3g} MHz\n{p.margin:+.1f} dB", (p.freq_hz / 1e6, p.level),
                    textcoords="offset points", xytext=(0, 9), ha="center", fontsize=7, color=col,
                    fontweight="bold", bbox=dict(fc="white", ec="none", alpha=0.8, pad=0.6))
    ax.set_xscale("log")
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
    ax.set_xlabel("Frequency (MHz)", labelpad=2)
    ax.set_ylabel(f"Level ({unit.replace('u', 'µ')})")
    ax.grid(True, which="both", alpha=0.25)
    ax.legend(fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.13), ncol=4, frameon=False)
    v = res.verdict
    ax.text(0.0, 1.015, f"{v}  (safety margin {res.safety_margin_db:g} dB, dashed)", transform=ax.transAxes,
            fontsize=11, fontweight="bold", color="white", va="bottom",
            bbox=dict(boxstyle="round", fc=VCOLOR[v], ec="none"))
    ax.set_title(title, loc="right", fontsize=11)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=120)
    if path:
        with open(path, "wb") as f:
            f.write(buf.getvalue())
    fig.clf()
    return base64.b64encode(buf.getvalue()).decode()


def _csv(rows: List[Dict], path: str) -> str:
    with open(path, "w", newline="", encoding="utf-8") as f:
        if rows:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(safe_dict(r) for r in rows)
    return path


def _excel(res: EmcResult, path: str) -> Optional[str]:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
    except ImportError:
        return None
    wb = Workbook()
    for title, rows in (("Summary", summary_rows(res)), ("Peaks", peak_rows(res))):
        ws = wb.active if title == "Summary" else wb.create_sheet(title)
        ws.title = title
        if not rows:
            continue
        ws.append(list(rows[0]))
        for c in ws[1]:
            c.font = Font(bold=True)
        for r in rows:
            ws.append(safe_row(r.values()))
            cell = ws.cell(ws.max_row, len(r))
            if r["verdict"] in VFILL:
                cell.fill = PatternFill("solid", fgColor=VFILL[r["verdict"]])
        for col in "ABCDEFG":
            ws.column_dimensions[col].width = 18
        ws.column_dimensions["A"].width = 40
    ws = wb.create_sheet("Scan")
    ws.append(["freq_mhz", "level"])
    for f, l in zip(res.freqs, res.levels):
        ws.append([round(f / 1e6, 6), round(l, 3)])
    wb.save(path)
    return path


def write_report(res: EmcResult, out_dir: str, name: str = "emc_prescan", title: str = "EMC pre-scan",
                 notes: str = "") -> List[str]:
    os.makedirs(out_dir, exist_ok=True)
    unit = res.results[0].limit.unit if res.results else "dBuV"
    base = os.path.join(out_dir, name)
    files = []
    img = plot(res, base + ".png", title, unit)
    if img:
        files.append(base + ".png")
    files.append(_csv(summary_rows(res), base + "_summary.csv"))
    files.append(_csv(peak_rows(res), base + "_peaks.csv"))
    x = _excel(res, base + ".xlsx")
    if x:
        files.append(x)

    e = html.escape
    def table(rows):
        if not rows:
            return "<p>No data</p>"
        head = "".join(f"<th>{e(k)}</th>" for k in rows[0])
        body = "".join("<tr>" + "".join(
            f'<td style="background:#{VFILL.get(str(v), "fff")}">{e(str(v))}</td>' if k == "verdict"
            else f"<td>{e(str(v))}</td>" for k, v in r.items()) + "</tr>" for r in rows)
        return f"<table><tr>{head}</tr>{body}</table>"
    v = res.verdict
    page = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>{e(title)}</title><style>
body{{font-family:Segoe UI,Arial,sans-serif;margin:32px;background:#fafafa;color:#222}}
.v{{display:inline-block;color:#fff;padding:6px 14px;border-radius:8px;font-weight:700;background:{VCOLOR[v]}}}
img{{max-width:100%;background:#fff;border-radius:8px;box-shadow:0 1px 3px #0002;margin-top:14px}}
table{{border-collapse:collapse;background:#fff;font-size:13px;margin-top:8px}}td,th{{border:1px solid #ddd;padding:5px 9px}}
th{{background:#eceff1}} .note{{color:#666;font-size:12px;margin-top:24px}}</style></head><body>
<h1>{e(title)}</h1><div style="color:#666">generated {datetime.now():%Y-%m-%d %H:%M} &middot; emcprecheck</div>
<p><span class="v">{v}</span> &nbsp; scan detector {e(res.detector)}, safety margin {res.safety_margin_db:g} dB</p>
{f'<p>{e(notes)}</p>' if notes else ''}
{f'<img src="data:image/png;base64,{img}">' if img else ''}
<h2>Summary per limit</h2>{table(summary_rows(res))}
<h2>Worst peaks (re-measure these with the QP / AV detector)</h2>{table(peak_rows(res))}
<p class="note">Pre-compliance result only. Not a substitute for testing at an accredited laboratory.
Peak detector readings compared with QP/AV limits are conservative.</p></body></html>"""
    with open(base + ".html", "w", encoding="utf-8") as f:
        f.write(page)
    files.insert(0, base + ".html")
    return files
