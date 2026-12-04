"""The MediaVault Pro window: a Video Library tab and a Music tab."""
from __future__ import annotations

import contextlib
import io
import os
import queue
import threading
import traceback
from pathlib import Path

from . import __version__


class _QueueWriter(io.TextIOBase):
    """File-like object that forwards complete lines to a queue."""

    def __init__(self, q: queue.Queue):
        self.q, self.buf = q, ""

    def writable(self):
        return True

    def write(self, s):
        self.buf += s
        while "\n" in self.buf:
            line, self.buf = self.buf.split("\n", 1)
            self.q.put(line)
        return len(s)

    def flush(self):
        if self.buf:
            self.q.put(self.buf)
            self.buf = ""


def build_music_tab(parent, root, lock: threading.Lock):
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    msgs: queue.Queue = queue.Queue()
    frm = ttk.Frame(parent, padding=10)

    folder_v, dest_v = tk.StringVar(), tk.StringVar()
    profile_v = tk.StringVar(value="default")
    apply_v, norm_v = tk.BooleanVar(value=False), tk.BooleanVar(value=False)

    def path_row(r, label, var):
        ttk.Label(frm, text=label).grid(row=r, column=0, sticky="w", pady=2)
        ttk.Entry(frm, textvariable=var).grid(row=r, column=1, columnspan=2, sticky="ew")

        def pick():
            v = filedialog.askdirectory()
            if v:
                var.set(os.path.normpath(v))
        ttk.Button(frm, text="Browse…", command=pick).grid(row=r, column=3, sticky="ew", padx=(6, 0))

    path_row(0, "Music folder", folder_v)
    path_row(1, "Pendrive / USB (for 'Make pendrive')", dest_v)

    of = ttk.Frame(frm)
    of.grid(row=2, column=0, columnspan=4, sticky="w", pady=6)
    ttk.Label(of, text="Profile").pack(side="left")
    ttk.Combobox(of, textvariable=profile_v, width=10, state="readonly",
                 values=["default", "tamil", "nasheed", "car"]).pack(side="left", padx=(4, 12))
    ttk.Checkbutton(of, text="Loudness normalise (remaster)", variable=norm_v).pack(side="left")
    ttk.Checkbutton(of, text="Apply changes (off = preview only)", variable=apply_v).pack(side="left", padx=12)

    log = tk.Text(frm, height=18, wrap="word", state="disabled", font=("Consolas", 9))

    def run(cmd: str, *extra: str, needs_dest: bool = False, changes: bool = True):
        folder = folder_v.get().strip()
        if not folder:
            messagebox.showwarning("Missing folder", "Choose a music folder first.")
            return
        argv = [cmd, folder]
        if needs_dest:
            if not dest_v.get().strip():
                messagebox.showwarning("Missing destination", "Choose the pendrive or USB folder.")
                return
            argv.append(dest_v.get().strip())
        argv += ["--profile", profile_v.get(), *extra]
        if changes and apply_v.get():
            if not messagebox.askyesno("Apply changes?",
                                       f"Run '{cmd}' and change files in\n{folder}?\n\n"
                                       "Use 'Undo last' to reverse it."):
                return
            argv.append("--apply")
        if not lock.acquire(blocking=False):
            messagebox.showinfo("Busy", "Another job is still running. Please wait for it to finish.")
            return

        def job():
            writer = _QueueWriter(msgs)
            try:
                from musicremaster.cli import main as music_main
                with contextlib.redirect_stdout(writer), contextlib.redirect_stderr(writer):
                    music_main(argv)
            except SystemExit:
                pass
            except Exception as e:
                msgs.put(f"ERROR: {e}")
                msgs.put(traceback.format_exc())
            finally:
                writer.flush()
                lock.release()
                mode = "applied" if "--apply" in argv else "preview only, nothing changed"
                msgs.put(f"— {cmd} done ({mode}) —")
        msgs.put(f"> music {' '.join(argv)}")
        threading.Thread(target=job, daemon=True).start()

    bf = ttk.Frame(frm)
    bf.grid(row=3, column=0, columnspan=4, sticky="ew", pady=4)
    buttons = [
        ("1. Audit", lambda: run("audit", changes=False)),
        ("2. Identify (Shazam)", lambda: run("identify", changes=False)),
        ("3. Fix tags", lambda: run("tag")),
        ("4. Rename files", lambda: run("rename")),
        ("5. Repair", lambda: run("repair")),
        ("6. Remaster 192k", lambda: run("remaster", *(["--normalize"] if norm_v.get() else []))),
        ("7. Make pendrive", lambda: run("pendrive", needs_dest=True)),
    ]
    for i, (label, fn) in enumerate(buttons):
        ttk.Button(bf, text=label, command=fn).grid(row=i // 4, column=i % 4, sticky="ew", padx=2, pady=2)
    ttk.Button(bf, text="Undo last", command=lambda: run("undo")).grid(row=1, column=3, sticky="ew", padx=2, pady=2)
    for c in range(4):
        bf.columnconfigure(c, weight=1)

    log.grid(row=4, column=0, columnspan=4, sticky="nsew")
    frm.columnconfigure(1, weight=1)
    frm.rowconfigure(4, weight=1)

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

    msgs.put("Pick a music folder and press Audit. Every step is a preview until you tick "
             "'Apply changes'. Reports and backups go in the _mmr folder inside your library.")
    pump()
    return frm


def main() -> int:
    import tkinter as tk
    from tkinter import ttk

    from medialib.gui import build_video_tab

    root = tk.Tk()
    root.title(f"MediaVault Pro {__version__}")
    root.geometry("960x680")
    icon = Path(__file__).with_name("app.ico")
    if os.name == "nt" and icon.is_file():
        try:
            root.iconbitmap(str(icon))
        except tk.TclError:
            pass
    lock = threading.Lock()
    nb = ttk.Notebook(root)
    nb.pack(fill="both", expand=True)
    nb.add(build_video_tab(nb, root, lock), text="  Video library  ")
    nb.add(build_music_tab(nb, root, lock), text="  Music  ")
    root.mainloop()
    return 0
