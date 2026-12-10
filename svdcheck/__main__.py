"""
svdcheck.__main__ — Command-Line Interface
==========================================
    svdcheck validate mcu.svd
    svdcheck verify-header mcu.svd vendor_regs.h
    svdcheck codegen mcu.svd --lang rust|zig|c -o regs.rs
"""

from __future__ import annotations

import argparse
import sys
from typing import List

from . import __version__
from .codegen import emit_c23, emit_rust, emit_zig
from .lint import lint_svd, verify_header_against_svd
from .parser import parse_svd


def main(argv: List[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="svdcheck", description="Static CMSIS-SVD register linter, C header verifier & C23/Rust/Zig codegen")
    p.add_argument("--version", action="version", version=f"svdcheck {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    pv = sub.add_parser("validate", help="validate SVD register bitfields for overlaps & overflows")
    pv.add_argument("svd")

    ph = sub.add_parser("verify-header", help="cross-check C #define macros against SVD definitions")
    ph.add_argument("svd")
    ph.add_argument("header")

    pc = sub.add_parser("codegen", help="generate typed C, Rust, or Zig definitions from SVD")
    pc.add_argument("svd")
    pc.add_argument("--lang", choices=["c", "rust", "zig"], default="rust")
    pc.add_argument("-o", "--output")

    args = p.parse_args(argv)
    try:
        with open(args.svd, "r", encoding="utf-8") as fh:
            dev = parse_svd(fh.read())
        if args.cmd == "validate":
            issues = lint_svd(dev)
            if issues:
                for iss in issues:
                    print(f"ERROR: {iss}", file=sys.stderr)
                sys.exit(1)
            print(f"SVD {dev.name} OK: {len(dev.peripherals)} peripheral(s)")
        elif args.cmd == "verify-header":
            with open(args.header, "r", encoding="utf-8") as fh:
                issues = lint_svd(dev) + verify_header_against_svd(dev, fh.read())
            if issues:
                for iss in issues:
                    print(f"ERROR: {iss}", file=sys.stderr)
                sys.exit(1)
            print(f"Header matches {dev.name} SVD cleanly")
        elif args.cmd == "codegen":
            out_txt = emit_c23(dev) if args.lang == "c" else (emit_rust(dev) if args.lang == "rust" else emit_zig(dev))
            if args.output:
                with open(args.output, "w", encoding="utf-8", newline="\n") as fh:
                    fh.write(out_txt)
                print(f"Generated {args.lang} bindings -> {args.output}")
            else:
                print(out_txt)
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
