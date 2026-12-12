"""
svdcheck.__main__ — Command-Line Interface
==========================================
    svdcheck validate mcu.svd [--json]
    svdcheck verify-header mcu.svd vendor_regs.h [--json]
    svdcheck inspect mcu.svd [--peripheral RCC] [--json]
    svdcheck codegen mcu.svd --lang rust|zig|c -o regs.rs
    svdcheck gui
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import List

from . import __version__
from .codegen import emit_c23, emit_rust, emit_zig
from .inspector import inspect_target, verify_target
from .parser import parse_svd


def _utf8_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except (AttributeError, ValueError):
            pass


def main(argv: List[str] | None = None) -> int:
    _utf8_console()
    p = argparse.ArgumentParser(
        prog="svdcheck",
        description="Static CMSIS-SVD register linter, C header verifier & C23/Rust/Zig codegen",
    )
    p.add_argument("--version", action="version", version=f"svdcheck {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    pv = sub.add_parser("validate", help="validate SVD register bitfields for overlaps & overflows")
    pv.add_argument("svd")
    pv.add_argument("--json", action="store_true", help="output machine-readable JSON")

    ph = sub.add_parser("verify-header", help="cross-check C #define macros against SVD definitions")
    ph.add_argument("svd")
    ph.add_argument("header")
    ph.add_argument("--json", action="store_true", help="output machine-readable JSON")

    pi = sub.add_parser("inspect", help="inspect peripherals, registers & bitfields in an SVD or C header")
    pi.add_argument("target")
    pi.add_argument("--peripheral", default=None, help="filter output to one peripheral name")
    pi.add_argument("--json", action="store_true", help="output machine-readable JSON")

    pc = sub.add_parser("codegen", help="generate typed C, Rust, or Zig definitions from SVD")
    pc.add_argument("svd")
    pc.add_argument("--lang", choices=["c", "rust", "zig"], default="rust")
    pc.add_argument("-o", "--output")
    pc.add_argument("--json", action="store_true", help="output JSON metadata when writing -o")

    sub.add_parser("gui", help="launch the SVDCheck Tkinter desktop GUI")

    args = p.parse_args(argv)
    try:
        if args.cmd == "gui":
            from .gui import launch_gui

            launch_gui()
            return 0

        if args.cmd == "validate":
            rep = verify_target(args.svd)
            if args.json:
                print(json.dumps(rep, indent=2))
            else:
                for w in rep["warnings"]:
                    print(f"WARNING: {w}", file=sys.stderr)
                if rep["issues"]:
                    for iss in rep["issues"]:
                        print(f"ERROR: {iss}", file=sys.stderr)
                else:
                    print(f"SVD {rep['device']} OK: {rep['peripherals']} peripheral(s)")
            return 0 if rep["ok"] else 1

        if args.cmd == "verify-header":
            rep = verify_target(args.svd, header_path=args.header)
            if args.json:
                print(json.dumps(rep, indent=2))
            else:
                for w in rep["warnings"]:
                    print(f"WARNING: {w}", file=sys.stderr)
                if rep["issues"]:
                    for iss in rep["issues"]:
                        print(f"ERROR: {iss}", file=sys.stderr)
                else:
                    print(f"Header matches {rep['device']} SVD cleanly")
            return 0 if rep["ok"] else 1

        if args.cmd == "inspect":
            info = inspect_target(args.target, peripheral=args.peripheral)
            if args.json:
                print(json.dumps(info, indent=2))
            elif info["kind"] == "c_header":
                print(f"C Header: {info['define_count']} integer #define(s)")
                for k, v in list(info["defines"].items())[:40]:
                    print(f"  {k:<32} = {v}")
            else:
                print(
                    f"SVD {info['name']}: {info['peripheral_count']} peripheral(s), "
                    f"{info['register_count']} register(s), {info['field_count']} field(s)"
                )
                for per in info["peripherals"]:
                    print(f"  {per['name']} @ 0x{per['base_address']:08X} ({len(per['registers'])} reg)")
                    for reg in per["registers"]:
                        print(f"    +0x{reg['offset']:04X}  {reg['name']:<16} ({reg['size_bits']}b, {len(reg['fields'])} fields)")
            return 0

        if args.cmd == "codegen":
            with open(args.svd, "r", encoding="utf-8-sig") as fh:
                dev = parse_svd(fh.read())
            out_txt = emit_c23(dev) if args.lang == "c" else (emit_rust(dev) if args.lang == "rust" else emit_zig(dev))
            if args.output:
                os.makedirs(os.path.dirname(os.path.abspath(args.output)) or ".", exist_ok=True)
                with open(args.output, "w", encoding="utf-8", newline="\n") as fh:
                    fh.write(out_txt)
                if args.json:
                    print(json.dumps({"output": os.path.abspath(args.output), "lang": args.lang, "bytes": len(out_txt)}, indent=2))
                else:
                    print(f"Generated {args.lang} bindings -> {args.output}")
            else:
                print(out_txt)
            return 0
        return 1
    except KeyboardInterrupt:
        print("ERROR: Interrupted", file=sys.stderr)
        return 130
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
