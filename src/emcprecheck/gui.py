"""
gui.py
Point-and-click window for emcprecheck. No Python knowledge needed.

    emcprecheck-gui        (or: emcprecheck gui, or: python -m emcprecheck gui)

1. Choose your scan file (CSV from your analyzer), or press a demo button.
2. Choose the standard / limit lines from the list (or your own limit CSV).
3. Add correction factor files (LISN, antenna factor, cable loss...).
4. Set the scan detector and safety margin, press Run.
Results: PASS / MARGINAL / FAIL banner, plot, summary, worst peaks and the
saved report files (HTML, Excel, CSV, PNG).
"""
from __future__ import annotations

import csv
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import List

from . import demo
from .analysis import evaluate, peak_rows, summary_rows
from .data import Factor, apply_factors, load_scan
from .limits import get_limits
from .report import write_report

STANDARDS = {
    "EN 55032 / CISPR 32 Class B, conducted (QP + AV)": ["conducted-b"],
    "EN 55032 / CISPR 32 Class A, conducted (QP + AV)": ["conducted-a"],
    "EN 55032 / CISPR 32 Class B, radiated 3 m (QP)": ["radiated-b-3m"],
    "EN 55032 / CISPR 32 Class B, radiated 10 m (QP)": ["radiated-b-10m"],
    "EN 55032 / CISPR 32 Class A, radiated 3 m (QP)": ["radiated-a-3m"],
    "EN 55032 / CISPR 32 Class A, radiated 10 m (QP)": ["radiated-a-10m"],
    "EN 55032 / CISPR 32 Class B, 1 to 6 GHz, 3 m (AV + PK)": ["radiated-b-1g"],
    "FCC Part 15 Class B, radiated 3 m (QP)": ["fcc-b-3m"],
    "My own limit line (CSV file)...": [],
}
VERDICT_STYLE = {"PASS": ("#2e7d32", "white"), "MARGINAL": ("#ef6c00", "white"),
                 "FAIL": ("#c62828", "white"), "NO DATA": ("#757575", "white")}


def open_path(path: str) -> None:
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except Exception as exc:
        messagebox.showerror("Open", str(exc))


class ImagePane(tk.Label):
    def __init__(self, master) -> None:
        super().__init__(master, bg="white")
        self.path = None
        self._photo = None
        self.bind("<Configure>", lambda e: self.show(self.path))

    def show(self, path) -> None:
        self.path = path
        if not path or not os.path.exists(path):
            return
        w, h = max(200, self.winfo_width() - 8), max(150, self.winfo_height() - 8)
        try:
            from PIL import Image, ImageTk
            im = Image.open(path)
            im.thumbnail((w, h))
            self._photo = ImageTk.PhotoImage(im)
        except ImportError:
            ph = tk.PhotoImage(file=path)
            k = max(1, int(max(ph.width() / w, ph.height() / h) + 0.999))
            self._photo = ph.subsample(k)
        self.configure(image=self._photo)


def fill_tree(tree: ttk.Treeview, rows: List[dict], tag_key: str = "verdict") -> None:
    tree.delete(*tree.get_children())
    cols = list(rows[0]) if rows else []
    tree["columns"] = cols
    for c in cols:
        tree.heading(c, text=c.replace("_", " "))
        tree.column(c, width=260 if c == "limit" else max(90, min(300, len(c) * 9)),
                    anchor="w" if c == "limit" else "center")
    for r in rows:
        tree.insert("", "end", values=[r.get(c, "") for c in cols], tags=(str(r.get(tag_key, "")),))


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("EMC pre-compliance checker")
        self.geometry("1240x760")
        self.minsize(1000, 640)
        self.q: "queue.Queue" = queue.Queue()
        self.files: List[str] = []
        s = ttk.Style(self)
        try:
            s.theme_use("clam")
        except tk.TclError:
            pass
        s.configure("H.TLabel", font=("Segoe UI", 15, "bold"))
        s.configure("Step.TLabelframe.Label", font=("Segoe UI", 10, "bold"))
        s.configure("Run.TButton", font=("Segoe UI", 11, "bold"), padding=8)
        self._build()
        self.after(100, self._drain)

    # ------------------------------------------------------------------ UI
    def _build(self) -> None:
        left = ttk.Frame(self, padding=12, width=380)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        ttk.Label(left, text="EMC pre-compliance", style="H.TLabel").pack(anchor="w")
        ttk.Label(left, text="Scan vs CISPR 32 / EN 55032 / FCC limits", foreground="#666").pack(anchor="w", pady=(0, 8))

        f1 = ttk.LabelFrame(left, text="1. Scan file (CSV)", style="Step.TLabelframe", padding=8)
        f1.pack(fill="x")
        self.scan = tk.StringVar()
        row = ttk.Frame(f1)
        row.pack(fill="x")
        ttk.Entry(row, textvariable=self.scan).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Browse...", command=self._pick_scan).pack(side="left", padx=(4, 0))
        drow = ttk.Frame(f1)
        drow.pack(fill="x", pady=(6, 0))
        ttk.Label(drow, text="Try a demo:").pack(side="left")
        ttk.Button(drow, text="Conducted", command=lambda: self._demo("conducted")).pack(side="left", padx=4)
        ttk.Button(drow, text="Radiated", command=lambda: self._demo("radiated")).pack(side="left")

        f2 = ttk.LabelFrame(left, text="2. Standard / limits", style="Step.TLabelframe", padding=8)
        f2.pack(fill="x", pady=(8, 0))
        self.std = tk.StringVar(value=list(STANDARDS)[0])
        cb = ttk.Combobox(f2, textvariable=self.std, values=list(STANDARDS), state="readonly")
        cb.pack(fill="x")
        cb.bind("<<ComboboxSelected>>", self._std_changed)
        self.custom = tk.StringVar()
        self.custom_row = ttk.Frame(f2)
        ttk.Entry(self.custom_row, textvariable=self.custom).pack(side="left", fill="x", expand=True)
        ttk.Button(self.custom_row, text="Browse...", command=self._pick_limit).pack(side="left", padx=(4, 0))

        f3 = ttk.LabelFrame(left, text="3. Correction factors (optional)", style="Step.TLabelframe", padding=8)
        f3.pack(fill="x", pady=(8, 0))
        ttk.Label(f3, text="LISN, antenna factor, cable loss, attenuator...", foreground="#666").pack(anchor="w")
        self.factor_list = tk.Listbox(f3, height=4)
        self.factor_list.pack(fill="x", pady=4)
        brow = ttk.Frame(f3)
        brow.pack(fill="x")
        ttk.Button(brow, text="Add file...", command=self._add_factor).pack(side="left")
        ttk.Button(brow, text="Remove", command=self._remove_factor).pack(side="left", padx=4)

        f4 = ttk.LabelFrame(left, text="4. Settings", style="Step.TLabelframe", padding=8)
        f4.pack(fill="x", pady=(8, 0))
        self.det = tk.StringVar(value="PK")
        self.margin = tk.DoubleVar(value=6.0)
        self.title_var = tk.StringVar(value="EMC pre-scan")
        for r, (lbl, widget) in enumerate([
            ("Scan detector", ttk.Combobox(f4, textvariable=self.det, values=["PK", "QP", "AV"], width=8, state="readonly")),
            ("Safety margin (dB)", ttk.Spinbox(f4, textvariable=self.margin, from_=0, to=20, increment=1, width=8)),
            ("Report title", ttk.Entry(f4, textvariable=self.title_var, width=24)),
        ]):
            ttk.Label(f4, text=lbl).grid(row=r, column=0, sticky="w", pady=2)
            widget.grid(row=r, column=1, sticky="w", padx=6)

        of = ttk.Frame(left)
        of.pack(fill="x", pady=(8, 0))
        ttk.Label(of, text="Save reports to").pack(anchor="w")
        self.out = tk.StringVar(value=os.path.abspath("emc_reports"))
        orow = ttk.Frame(of)
        orow.pack(fill="x")
        ttk.Entry(orow, textvariable=self.out).pack(side="left", fill="x", expand=True)
        ttk.Button(orow, text="...", width=3, command=self._pick_out).pack(side="left", padx=(4, 0))

        self.run_btn = ttk.Button(left, text="Run check", style="Run.TButton", command=self._run)
        self.run_btn.pack(fill="x", pady=(12, 4))
        self.prog = ttk.Progressbar(left, mode="indeterminate")
        self.prog.pack(fill="x")

        right = ttk.Frame(self, padding=(0, 12, 12, 12))
        right.pack(side="left", fill="both", expand=True)
        self.banner = tk.Label(right, text="Choose a scan file and press Run", font=("Segoe UI", 16, "bold"),
                               bg="#e0e0e0", fg="#333", pady=8)
        self.banner.pack(fill="x")
        self.nb = ttk.Notebook(right)
        self.nb.pack(fill="both", expand=True, pady=(8, 0))
        pf = ttk.Frame(self.nb)
        self.nb.add(pf, text="Plot")
        self.img = ImagePane(pf)
        self.img.pack(fill="both", expand=True)
        self.sum_tree = self._tree_tab("Summary")
        self.peak_tree = self._tree_tab("Worst peaks")
        ff = ttk.Frame(self.nb, padding=8)
        self.nb.add(ff, text="Report files")
        ttk.Button(ff, text="Open HTML report", command=self._open_html).pack(anchor="w")
        ttk.Button(ff, text="Open report folder", command=lambda: open_path(self.out.get())).pack(anchor="w", pady=4)
        self.file_list = tk.Listbox(ff, font=("Consolas", 10))
        self.file_list.pack(fill="both", expand=True, pady=(6, 0))
        self.file_list.bind("<Double-Button-1>", lambda e: self._open_sel())

    def _tree_tab(self, name: str) -> ttk.Treeview:
        f = ttk.Frame(self.nb)
        self.nb.add(f, text=name)
        t = ttk.Treeview(f, show="headings")
        sb = ttk.Scrollbar(f, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=sb.set)
        t.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        t.tag_configure("PASS", background="#e8f5e9")
        t.tag_configure("MARGINAL", background="#fff3e0")
        t.tag_configure("FAIL", background="#ffebee")
        return t

    # ------------------------------------------------------------ actions
    def _pick_scan(self) -> None:
        p = filedialog.askopenfilename(title="Scan file", filetypes=[("CSV", "*.csv *.txt"), ("All", "*.*")])
        if p:
            self.scan.set(p)

    def _pick_limit(self) -> None:
        p = filedialog.askopenfilename(title="Limit line CSV", filetypes=[("CSV", "*.csv"), ("All", "*.*")])
        if p:
            self.custom.set(p)

    def _pick_out(self) -> None:
        p = filedialog.askdirectory()
        if p:
            self.out.set(p)

    def _std_changed(self, _e=None) -> None:
        if STANDARDS[self.std.get()]:
            self.custom_row.pack_forget()
        else:
            self.custom_row.pack(fill="x", pady=(6, 0))

    def _add_factor(self) -> None:
        for p in filedialog.askopenfilenames(title="Correction factor files", filetypes=[("CSV", "*.csv"), ("All", "*.*")]):
            self.factor_list.insert("end", p)

    def _remove_factor(self) -> None:
        for i in reversed(self.factor_list.curselection()):
            self.factor_list.delete(i)

    def _write_csv(self, path, header, rows) -> str:
        with open(path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(header)
            w.writerows(rows)
        return path

    def _demo(self, kind: str) -> None:
        d = os.path.join(self.out.get(), "demo_inputs")
        os.makedirs(d, exist_ok=True)
        self.factor_list.delete(0, "end")
        if kind == "conducted":
            f, l = demo.conducted_scan()
            self.scan.set(self._write_csv(os.path.join(d, "conducted_scan.csv"), ["freq_hz", "level_dbuv"], zip(f, l)))
            self.factor_list.insert("end", self._write_csv(os.path.join(d, "lisn_factor.csv"), ["freq_mhz", "db"],
                                                           [(0.15, 0.4), (1, 0.2), (10, 0.3), (30, 0.6)]))
            self.std.set(list(STANDARDS)[0])
            self.title_var.set("Conducted emissions (demo)")
        else:
            f, l = demo.radiated_scan()
            self.scan.set(self._write_csv(os.path.join(d, "radiated_scan_raw.csv"), ["freq_hz", "level_dbuv"], zip(f, l)))
            for fac in demo.antenna_and_cable():
                name = fac.name.replace(" ", "_") + ".csv"
                self.factor_list.insert("end", self._write_csv(
                    os.path.join(d, name), ["freq_hz", "db"], [(10 ** x, v) for x, v in zip(fac.f, fac.v)]))
            self.std.set("EN 55032 / CISPR 32 Class B, radiated 3 m (QP)")
            self.title_var.set("Radiated emissions at 3 m (demo)")
        self._std_changed()

    def _run(self) -> None:
        if not self.scan.get():
            messagebox.showinfo("Scan file", "Choose a scan file first (or press a demo button).")
            return
        limits = STANDARDS[self.std.get()] or [self.custom.get()]
        if not limits[0]:
            messagebox.showinfo("Limit line", "Choose your limit line CSV file.")
            return
        args = (self.scan.get(), limits, list(self.factor_list.get(0, "end")), self.det.get(),
                float(self.margin.get()), self.out.get(), self.title_var.get())
        self.run_btn.state(["disabled"])
        self.prog.start(12)
        self.banner.configure(text="Checking...", bg="#fff3cd", fg="#7a5b00")

        def work():
            try:
                scan, lim, facs, det, margin, out, title = args
                fr, lv = load_scan(scan)
                lv = apply_factors(fr, lv, [Factor.from_csv(x) for x in facs])
                res = evaluate(fr, lv, get_limits(lim), det, margin)
                name = os.path.splitext(os.path.basename(scan))[0]
                self.q.put(("done", (res, write_report(res, out, name, title))))
            except Exception as exc:
                self.q.put(("error", exc))
        threading.Thread(target=work, daemon=True).start()

    def _drain(self) -> None:
        try:
            while True:
                kind, payload = self.q.get_nowait()
                self.prog.stop()
                self.run_btn.state(["!disabled"])
                if kind == "error":
                    self.banner.configure(text="Could not read the files", bg="#ffebee", fg="#c62828")
                    messagebox.showerror("Error", f"{payload}\n\nCheck that the scan CSV has a frequency and a level column.")
                else:
                    self._show(*payload)
        except queue.Empty:
            pass
        self.after(100, self._drain)

    def _show(self, res, files) -> None:
        bg, fg = VERDICT_STYLE[res.verdict]
        worst = min((r for r in res.results if r.worst_margin == r.worst_margin),
                    key=lambda r: r.worst_margin, default=None)
        extra = f"   worst margin {worst.worst_margin:+.1f} dB at {worst.worst_freq_hz/1e6:.3f} MHz" if worst else ""
        self.banner.configure(text=f"{res.verdict}{extra}", bg=bg, fg=fg)
        fill_tree(self.sum_tree, summary_rows(res))
        fill_tree(self.peak_tree, peak_rows(res))
        self.files = files
        self.file_list.delete(0, "end")
        for f in files:
            self.file_list.insert("end", os.path.abspath(f))
        self.img.show(next((f for f in files if f.endswith(".png")), None))
        self.nb.select(0)

    def _open_html(self) -> None:
        h = next((f for f in self.files if f.endswith(".html")), None)
        if h:
            open_path(os.path.abspath(h))

    def _open_sel(self) -> None:
        sel = self.file_list.curselection()
        if sel:
            open_path(self.file_list.get(sel[0]))


def main() -> None:
    App().mainloop()


if __name__ == "__main__":
    main()
