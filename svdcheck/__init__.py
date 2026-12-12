"""svdcheck — CMSIS-SVD register linter, C header verifier & C23/Rust/Zig codegen."""

from __future__ import annotations

__version__ = "0.2.0"

from .codegen import emit_c23, emit_rust, emit_zig
from .inspector import format_register_bitfields, inspect_target, verify_target
from .lint import lint_svd, parse_c_header_defines, safe_c_int_expr, verify_header_against_svd
from .parser import SvdDevice, SvdError, SvdField, SvdPeripheral, SvdRegister, parse_svd

__all__ = [
    "__version__",
    "SvdError",
    "SvdField",
    "SvdRegister",
    "SvdPeripheral",
    "SvdDevice",
    "parse_svd",
    "safe_c_int_expr",
    "parse_c_header_defines",
    "lint_svd",
    "verify_header_against_svd",
    "emit_c23",
    "emit_rust",
    "emit_zig",
    "format_register_bitfields",
    "inspect_target",
    "verify_target",
]
