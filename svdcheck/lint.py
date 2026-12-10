"""
svdcheck.lint — Bitfield Overlap, Width, Offset & C Header Cross-Verifier
==========================================================================
Detects overlapping SVD bitfields, width overflows, offset alignment bugs,
and verifies C vendor ``#define PERIPH_REG_FIELD`` / ``_Pos`` / ``_Msk``
macros against the SVD without regex guesswork or ``eval()``.
"""

from __future__ import annotations

import ast
import operator
import re
from typing import Dict, List

from .parser import SvdDevice

_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.LShift: operator.lshift,
    ast.RShift: operator.rshift,
    ast.BitOr: operator.or_,
    ast.BitAnd: operator.and_,
    ast.BitXor: operator.xor,
}


def safe_c_int_expr(expr: str) -> int | None:
    """Safely evaluate integer C constant expressions like ``(3UL << 12) | 0x1U``."""
    s = re.sub(r"/\*.*?\*/", "", expr).strip()
    if not s:
        return None
    # Remove outer C casts like ((uint32_t)...) and U/UL/ULL suffixes on literals
    s = re.sub(r"\(\s*(?:uint\d+_t|int\d+_t|unsigned|long)\s*\)", "", s)
    s = re.sub(r"(?<=[0-9A-Fa-f])[UuLl]+\b", "", s)
    try:
        node = ast.parse(s, mode="eval").body
    except SyntaxError:
        return None

    def ev(n: ast.AST) -> int:
        if isinstance(n, ast.Constant) and isinstance(n.value, int):
            return int(n.value)
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.Invert):
            return ~ev(n.operand) & 0xFFFFFFFF
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
            return -ev(n.operand)
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.left), ev(n.right))
        raise ValueError("Unsupported C macro node")

    try:
        return ev(node)
    except ValueError:
        return None


def parse_c_header_defines(header_text: str) -> Dict[str, int]:
    defines: Dict[str, int] = {}
    for line in header_text.splitlines():
        m = re.match(r"^\s*#\s*define\s+([A-Za-z_][A-Za-z0-9_]*)\s+(.+)$", line)
        if not m:
            continue
        name, val_expr = m.group(1), m.group(2).split("//", 1)[0].strip()
        val = safe_c_int_expr(val_expr)
        if val is not None:
            defines[name] = val
    return defines


def lint_svd(dev: SvdDevice) -> List[str]:
    issues: List[str] = []
    for p in dev.peripherals:
        seen_regs: Dict[int, str] = {}
        for r in p.registers:
            if r.offset % max(1, r.size_bits // 8) != 0:
                issues.append(f"{p.name}.{r.name}: offset 0x{r.offset:X} unaligned for {r.size_bits}-bit register")
            if r.offset in seen_regs:
                issues.append(f"{p.name}: duplicate register offset 0x{r.offset:X} ({seen_regs[r.offset]} & {r.name})")
            seen_regs[r.offset] = r.name

            used_bits = 0
            for f in r.fields:
                if f.width <= 0 or f.lsb < 0 or f.lsb + f.width > r.size_bits:
                    issues.append(
                        f"{p.name}.{r.name}.{f.name}: bit range [{f.lsb + f.width - 1}:{f.lsb}] exceeds {r.size_bits} bits"
                    )
                    continue
                if used_bits & f.mask:
                    issues.append(f"{p.name}.{r.name}.{f.name}: bitmask 0x{f.mask:X} overlaps sibling field")
                used_bits |= f.mask
    return issues


def verify_header_against_svd(dev: SvdDevice, header_text: str) -> List[str]:
    """Compare CMSIS-style C ``PERIPH_REG_FIELD[_Pos|_Msk]`` defines against SVD."""
    defs = parse_c_header_defines(header_text)
    issues: List[str] = []
    for p in dev.peripherals:
        for r in p.registers:
            for f in r.fields:
                prefix = f"{p.name}_{r.name}_{f.name}"
                if prefix + "_Pos" in defs and defs[prefix + "_Pos"] != f.lsb:
                    issues.append(
                        f"Header mismatch on {prefix}_Pos: header={defs[prefix + '_Pos']}, svd={f.lsb}"
                    )
                if prefix + "_Msk" in defs and (defs[prefix + "_Msk"] & 0xFFFFFFFF) != (f.mask & 0xFFFFFFFF):
                    issues.append(
                        f"Header mismatch on {prefix}_Msk: header=0x{defs[prefix + '_Msk']:X}, svd=0x{f.mask:X}"
                    )
                if prefix in defs and (defs[prefix] & 0xFFFFFFFF) != (f.mask & 0xFFFFFFFF):
                    issues.append(
                        f"Header mismatch on {prefix}: header=0x{defs[prefix]:X}, svd=0x{f.mask:X}"
                    )
    return issues
