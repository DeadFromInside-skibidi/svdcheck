"""
svdcheck.gui — Windows-10-Style Tkinter SVD Linter, Bitfield Explorer & Codegen
==============================================================================
"""

from __future__ import annotations

import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk
from typing import Any, Callable, Optional, Tuple

from . import __version__
from .codegen import emit_c23, emit_rust, emit_zig
from .inspector import format_register_bitfields, verify_target
from .parser import SvdDevice, parse_svd


def _apply_win10_style(root: tk.Tk) -> None:
    style = ttk.Style(root)
    for theme in ("vista", "winnative", "clam"):
        if theme in style.theme_names():
            style.theme_use(theme)
            break
    root.configure(bg="#F0F0F0")
    style.configure("TFrame", background="#F0F0F0")
    style.configure("TLabel", background="#F0F0F0", font=("Segoe UI", 9))
    style.configure("Header.TLabel", background="#F0F0F0", font=("Segoe UI", 10, "bold"))
    style.configure("TButton", font=("Segoe UI", 9), padding=(10, 4))


class SvdCheckApp:
    """Tkinter desktop window for SVDCheck."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(f"SVDCheck {__version__} — CMSIS-SVD Linter & Codegen")
        self.root.geometry("880x620")
        self.root.minsize(740, 500)
        _apply_win10_style(self.root)

        self._queue: queue.Queue[Tuple[str, bool, Any]] = queue.Queue()
        self._busy = False
        self._loaded_dev: Optional[SvdDevice] = None
        self.status_var = tk.StringVar(value="Ready.")
        self._build_ui()
        self.root.after(60, self._poll_queue)

    def _build_ui(self) -> None:
        top = ttk.Frame(self.root, padding=(10, 10, 10, 0))
        top.pack(fill=tk.X)
        ttk.Label(top, text="SVD File:").pack(side=tk.LEFT)
        self.svd_var = tk.StringVar()
        ttk.Entry(top, textvariable=self.svd_var).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=6)
        ttk.Button(top, text="Browse…", command=self._pick_svd).pack(side=tk.LEFT)

        nb = ttk.Notebook(self.root)
        nb.pack(fill=tk.BOTH, expand=True, padx=10, pady=(8, 4))

        self._build_tab_verify(nb)
        self._build_tab_explorer(nb)
        self._build_tab_codegen(nb)

        bar = ttk.Frame(self.root)
        bar.pack(fill=tk.X, padx=10, pady=(0, 8))
        ttk.Label(bar, textvariable=self.status_var).pack(side=tk.LEFT)

    def _build_tab_verify(self, nb: ttk.Notebook) -> None:
        tab = ttk.Frame(nb, padding=10)
        nb.add(tab, text="Validate & Verify Header")

        row = ttk.Frame(tab)
        row.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(row, text="C Header (.h, optional):").pack(side=tk.LEFT)
        self.hdr_var = tk.StringVar()
        ttk.Entry(row, textvariable=self.hdr_var).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=6)
        ttk.Button(row, text="Browse…", command=self._pick_hdr).pack(side=tk.LEFT)

        btns = ttk.Frame(tab)
        btns.pack(fill=tk.X, pady=(0, 8))
        ttk.Button(btns, text="Validate SVD", command=lambda: self._run_verify(False)).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(btns, text="Verify C Header vs SVD", command=lambda: self._run_verify(True)).pack(side=tk.LEFT)

        self.verify_log = scrolledtext.ScrolledText(tab, height=20, font=("Consolas", 9), wrap=tk.NONE)
        self.verify_log.pack(fill=tk.BOTH, expand=True)

    def _build_tab_explorer(self, nb: ttk.Notebook) -> None:
        tab = ttk.Frame(nb, padding=10)
        nb.add(tab, text="Bitfield Explorer")

        bar = ttk.Frame(tab)
        bar.pack(fill=tk.X, pady=(0, 8))
        ttk.Button(bar, text="Load Peripherals", command=self._load_explorer).pack(side=tk.LEFT)

        panes = ttk.Frame(tab)
        panes.pack(fill=tk.BOTH, expand=True)
        panes.columnconfigure(0, weight=1)
        panes.columnconfigure(1, weight=1)
        panes.columnconfigure(2, weight=2)
        panes.rowconfigure(1, weight=1)

        ttk.Label(panes, text="Peripherals:", style="Header.TLabel").grid(row=0, column=0, sticky=tk.W)
        ttk.Label(panes, text="Registers:", style="Header.TLabel").grid(row=0, column=1, sticky=tk.W, padx=6)
        ttk.Label(panes, text="Bitfields:", style="Header.TLabel").grid(row=0, column=2, sticky=tk.W)

        self.periph_list = tk.Listbox(panes, exportselection=False, font=("Consolas", 9))
        self.periph_list.grid(row=1, column=0, sticky=tk.NSEW)
        self.periph_list.bind("<<ListboxSelect>>", self._on_periph_select)

        self.reg_list = tk.Listbox(panes, exportselection=False, font=("Consolas", 9))
        self.reg_list.grid(row=1, column=1, sticky=tk.NSEW, padx=6)
        self.reg_list.bind("<<ListboxSelect>>", self._on_reg_select)

        self.bits_text = scrolledtext.ScrolledText(panes, font=("Consolas", 9), wrap=tk.NONE)
        self.bits_text.grid(row=1, column=2, sticky=tk.NSEW)

    def _build_tab_codegen(self, nb: ttk.Notebook) -> None:
        tab = ttk.Frame(nb, padding=10)
        nb.add(tab, text="Codegen (C23 / Rust / Zig)")

        bar = ttk.Frame(tab)
        bar.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(bar, text="Language:").pack(side=tk.LEFT)
        self.lang_var = tk.StringVar(value="rust")
        ttk.Combobox(bar, textvariable=self.lang_var, values=["c", "rust", "zig"], width=8, state="readonly").pack(
            side=tk.LEFT, padx=(6, 12)
        )
        ttk.Button(bar, text="Generate Preview", command=self._run_codegen).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(bar, text="Save As…", command=self._save_codegen).pack(side=tk.LEFT)

        self.code_text = scrolledtext.ScrolledText(tab, height=20, font=("Consolas", 9), wrap=tk.NONE)
        self.code_text.pack(fill=tk.BOTH, expand=True)

    # ------------------------------------------------------------------
    # Dialogs & Thread Plumbing
    # ------------------------------------------------------------------
    def _pick_svd(self) -> None:
        p = filedialog.askopenfilename(title="Select CMSIS-SVD file", filetypes=[("SVD / XML", "*.svd *.xml"), ("All", "*.*")])
        if p:
            self.svd_var.set(p)

    def _pick_hdr(self) -> None:
        p = filedialog.askopenfilename(title="Select C header", filetypes=[("C Headers", "*.h *.hpp"), ("All", "*.*")])
        if p:
            self.hdr_var.set(p)

    def _start_worker(self, tag: str, fn: Callable[[], Any]) -> None:
        if self._busy:
            messagebox.showinfo("Busy", "An operation is already running.")
            return
        self._busy = True
        self.status_var.set("Working…")

        def worker() -> None:
            try:
                res = fn()
                self._queue.put((tag, True, res))
            except Exception as exc:  # noqa: BLE001
                self._queue.put((tag, False, str(exc)))

        threading.Thread(target=worker, daemon=True).start()

    def _poll_queue(self) -> None:
        try:
            while True:
                tag, ok, payload = self._queue.get_nowait()
                self._busy = False
                if not ok:
                    target = self.code_text if tag == "codegen" else self.verify_log
                    target.delete("1.0", tk.END)
                    target.insert("1.0", f"ERROR: {payload}")
                    self.status_var.set(f"Error: {payload}")
                elif tag == "verify":
                    self.verify_log.delete("1.0", tk.END)
                    self.verify_log.insert("1.0", payload["text"])
                    self.status_var.set("OK" if payload["ok"] else "Issues found.")
                elif tag == "explorer":
                    self._loaded_dev = payload
                    self.periph_list.delete(0, tk.END)
                    self.reg_list.delete(0, tk.END)
                    self.bits_text.delete("1.0", tk.END)
                    for per in payload.peripherals:
                        self.periph_list.insert(tk.END, f"{per.name} (0x{per.base_address:08X})")
                    self.status_var.set(f"Loaded {payload.name}: {len(payload.peripherals)} peripherals.")
                elif tag == "codegen":
                    self.code_text.delete("1.0", tk.END)
                    self.code_text.insert("1.0", payload)
                    self.status_var.set("Generated code preview.")
        except queue.Empty:
            pass
        self.root.after(60, self._poll_queue)

    def _run_verify(self, with_header: bool) -> None:
        svd = self.svd_var.get().strip()
        hdr = self.hdr_var.get().strip() if with_header else None
        if not svd:
            messagebox.showwarning("Missing SVD", "Select a .svd file first.")
            return
        if with_header and not hdr:
            messagebox.showwarning("Missing Header", "Select a .h file to verify.")
            return

        def task() -> dict[str, Any]:
            rep = verify_target(svd, header_path=hdr)
            lines = [
                f"{'✓ PASS' if rep['ok'] else '✗ FAIL'} — {rep['device'] or '(parse error)'} "
                f"({rep['peripherals']} peripheral(s))"
            ]
            for w in rep["warnings"]:
                lines.append(f"  ! warning: {w}")
            for iss in rep["issues"]:
                lines.append(f"  - ERROR: {iss}")
            return {"ok": rep["ok"], "text": "\n".join(lines)}

        self._start_worker("verify", task)

    def _load_explorer(self) -> None:
        svd = self.svd_var.get().strip()
        if not svd:
            messagebox.showwarning("Missing SVD", "Select a .svd file first.")
            return

        def task() -> SvdDevice:
            with open(svd, "r", encoding="utf-8-sig") as fh:
                return parse_svd(fh.read())

        self._start_worker("explorer", task)

    def _on_periph_select(self, _evt: Any) -> None:
        if self._loaded_dev is None or not self.periph_list.curselection():
            return
        idx = self.periph_list.curselection()[0]
        per = self._loaded_dev.peripherals[idx]
        self.reg_list.delete(0, tk.END)
        self.bits_text.delete("1.0", tk.END)
        for reg in per.registers:
            self.reg_list.insert(tk.END, f"{reg.name} (+0x{reg.offset:04X})")

    def _on_reg_select(self, _evt: Any) -> None:
        if self._loaded_dev is None or not self.periph_list.curselection() or not self.reg_list.curselection():
            return
        p_idx = self.periph_list.curselection()[0]
        r_idx = self.reg_list.curselection()[0]
        reg = self._loaded_dev.peripherals[p_idx].registers[r_idx]
        self.bits_text.delete("1.0", tk.END)
        self.bits_text.insert("1.0", format_register_bitfields(reg))

    def _run_codegen(self) -> None:
        svd = self.svd_var.get().strip()
        if not svd:
            messagebox.showwarning("Missing SVD", "Select a .svd file first.")
            return
        lang = self.lang_var.get().strip()

        def task() -> str:
            with open(svd, "r", encoding="utf-8-sig") as fh:
                dev = parse_svd(fh.read())
            if lang == "c":
                return emit_c23(dev)
            if lang == "zig":
                return emit_zig(dev)
            return emit_rust(dev)

        self._start_worker("codegen", task)

    def _save_codegen(self) -> None:
        txt = self.code_text.get("1.0", tk.END).strip()
        if not txt:
            messagebox.showinfo("Nothing to save", "Generate bindings first.")
            return
        ext = {"c": ".h", "rust": ".rs", "zig": ".zig"}.get(self.lang_var.get(), ".txt")
        out = filedialog.asksaveasfilename(title="Save generated bindings", defaultextension=ext)
        if not out:
            return
        with open(out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(txt + "\n")
        self.status_var.set(f"Saved -> {out}")


def launch_gui() -> None:
    root = tk.Tk()
    SvdCheckApp(root)
    root.mainloop()
