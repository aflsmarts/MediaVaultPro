"""Tkinter desktop interface (bundled into MediaLibraryManager.exe)."""
from __future__ import annotations

import json
import os
import queue
import threading
import traceback
from pathlib import Path

from . import __version__, organizer, report
from .config import load_config
from .engine import Options, run_audit
from .probe import find_tool


def main() -> int:
    import tkinter as tk

    root = tk.Tk()
    root.title(f"Media Library Manager {__version__}")
    root.geometry("900x640")
    build_video_tab(root, root).pack(fill="both", expand=True)
    root.mainloop()
    return 0


def build_video_tab(parent, root, busy_lock=None):
    """Build the video-library panel inside `parent` and return its frame.
    `busy_lock` (a threading.Lock) can be shared with other panels so only
    one job runs at a time."""
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    msgs: queue.Queue = queue.Queue()
    state = {"plan": None}
    lock = busy_lock or threading.Lock()

    frm = ttk.Frame(parent, padding=10)

    # --- source folders
    ttk.Label(frm, text="Library folders to scan").grid(row=0, column=0, sticky="w")
    src_list = tk.Listbox(frm, height=4)
    src_list.grid(row=1, column=0, columnspan=3, sticky="nsew")
    bf = ttk.Frame(frm)
    bf.grid(row=1, column=3, sticky="n", padx=(6, 0))

    def add_src():
        d = filedialog.askdirectory(title="Add library folder")
        if d:
            src_list.insert("end", os.path.normpath(d))

    def rm_src():
        for i in reversed(src_list.curselection()):
            src_list.delete(i)

    ttk.Button(bf, text="Add…", command=add_src).pack(fill="x")
    ttk.Button(bf, text="Remove", command=rm_src).pack(fill="x", pady=4)

    # --- destination / output
    dest_v = tk.StringVar()
    out_v = tk.StringVar(value=str(Path.home() / "MediaLibrary_Report"))
    ratings_v, omdb_v = tk.StringVar(), tk.StringVar()
    minr_v = tk.StringVar(value="5.5")

    def path_row(r, label, var, is_file=False):
        ttk.Label(frm, text=label).grid(row=r, column=0, sticky="w", pady=2)
        ttk.Entry(frm, textvariable=var).grid(row=r, column=1, columnspan=2, sticky="ew")

        def pick():
            v = filedialog.askopenfilename(filetypes=[("CSV", "*.csv")]) if is_file \
                else filedialog.askdirectory()
            if v:
                var.set(os.path.normpath(v))
        ttk.Button(frm, text="Browse…", command=pick).grid(row=r, column=3, sticky="ew", padx=(6, 0))

    path_row(2, "Organised library (destination)", dest_v)
    path_row(3, "Reports folder", out_v)
    path_row(4, "Ratings CSV (optional)", ratings_v, is_file=True)
    ttk.Label(frm, text="OMDb API key (optional)").grid(row=5, column=0, sticky="w")
    ttk.Entry(frm, textvariable=omdb_v, show="•").grid(row=5, column=1, sticky="ew")
    ttk.Label(frm, text="Min rating").grid(row=5, column=2, sticky="e")
    ttk.Entry(frm, textvariable=minr_v, width=6).grid(row=5, column=3, sticky="w", padx=(6, 0))

    # --- options
    deep_v, probe_v, dupes_v, full_v = (tk.BooleanVar(value=v) for v in (False, True, True, False))
    of = ttk.Frame(frm)
    of.grid(row=6, column=0, columnspan=4, sticky="w", pady=6)
    ttk.Checkbutton(of, text="Read video info (ffprobe)", variable=probe_v).pack(side="left")
    ttk.Checkbutton(of, text="Find duplicates", variable=dupes_v).pack(side="left", padx=8)
    ttk.Checkbutton(of, text="Full-file hash verify (slow)", variable=full_v).pack(side="left")
    ttk.Checkbutton(of, text="Deep animation check (slow)", variable=deep_v).pack(side="left", padx=8)

    # --- actions
    af = ttk.Frame(frm)
    af.grid(row=7, column=0, columnspan=4, sticky="ew", pady=4)
    log = tk.Text(frm, height=18, wrap="word", state="disabled", font=("Consolas", 9))
    log.grid(row=8, column=0, columnspan=4, sticky="nsew")
    frm.columnconfigure(1, weight=1)
    frm.rowconfigure(8, weight=1)

    def write(line):
        msgs.put(line)

    def pump():
        try:
            while True:
                line = msgs.get_nowait()
                log.configure(state="normal")
                log.insert("end", line + "\n")
                log.see("end")
                log.configure(state="disabled")
        except queue.Empty:
            pass
        root.after(150, pump)

    def opts():
        roots = list(src_list.get(0, "end"))
        if not roots:
            raise ValueError("Add at least one library folder.")
        try:
            mr = float(minr_v.get()) if minr_v.get().strip() else None
        except ValueError:
            raise ValueError("Min rating must be a number like 5.5")
        return Options(roots=roots, out=out_v.get(), dest=dest_v.get() or None,
                       deep=deep_v.get(), probe=probe_v.get(), dupes=dupes_v.get(),
                       verify="full" if full_v.get() else "sample",
                       ratings_csv=ratings_v.get() or None, omdb_key=omdb_v.get() or None,
                       min_rating=mr)

    def background(fn):
        if not lock.acquire(blocking=False):
            messagebox.showinfo("Busy", "Another job is still running. Please wait for it to finish.")
            return

        def runner():
            try:
                fn()
            except Exception as e:
                write(f"ERROR: {e}")
                write(traceback.format_exc())
            finally:
                lock.release()
                write("— done —")
        threading.Thread(target=runner, daemon=True).start()

    def do_audit(with_plan: bool):
        try:
            o = opts()
            if with_plan and not o.dest:
                raise ValueError("Choose a destination folder for the organised library.")
        except ValueError as e:
            messagebox.showwarning("Missing input", str(e))
            return

        def job():
            cfg = load_config(None)
            res = run_audit(o, cfg, write)
            out = Path(o.out)
            plan = None
            if with_plan:
                plan = organizer.build_plan(res["records"], cfg, o.dest)
                (out / "plan.json").write_text(json.dumps(plan, indent=1), encoding="utf-8")
                state["plan"] = (plan, out)
                write(f"Plan ready: {len(plan)} moves (preview). Review the report, "
                      "then press 'Apply plan'.")
            report.write_csvs(out, res["records"], res["dupes"], plan)
            html = report.write_html(out, res["records"], res["dupes"], plan, o.roots)
            write(f"Report: {html}")
            if os.name == "nt":
                os.startfile(html)  # type: ignore[attr-defined]
        background(job)

    def do_apply():
        if not state["plan"]:
            messagebox.showinfo("No plan", "Run 'Preview organise' first.")
            return
        plan, out = state["plan"]
        if not messagebox.askyesno("Move files?",
                                   f"Move {len(plan)} files now?\n\nNothing is deleted, "
                                   f"and you can undo with the undo log in\n{out}"):
            return
        background(lambda: organizer.apply_plan(plan, out / "undo_log.jsonl", write))
        state["plan"] = None

    def do_undo():
        f = filedialog.askopenfilename(title="Choose undo_log.jsonl",
                                       initialdir=out_v.get(),
                                       filetypes=[("Undo log", "*.jsonl")])
        if f and messagebox.askyesno("Undo", "Move every file in this log back?"):
            background(lambda: organizer.undo(Path(f), write))

    ttk.Button(af, text="1. Audit (report only)", command=lambda: do_audit(False)).pack(side="left")
    ttk.Button(af, text="2. Preview organise", command=lambda: do_audit(True)).pack(side="left", padx=6)
    ttk.Button(af, text="3. Apply plan", command=do_apply).pack(side="left")
    ttk.Button(af, text="Undo…", command=do_undo).pack(side="right")

    write(f"ffprobe: {find_tool('ffprobe') or 'not found (names/sizes only)'}")
    write(f"ffmpeg:  {find_tool('ffmpeg') or 'not found (no deep animation check)'}")
    write("Add folders, then run an Audit. Nothing moves until you press Apply plan.")
    pump()
    return frm
