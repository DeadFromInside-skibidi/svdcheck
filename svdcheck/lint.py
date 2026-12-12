"""
svdcheck.lint — Bitfield Overlap, Width, Offset & C Header Cross-Verifier
==========================================================================
Detects overlapping SVD bitfields, width overflows, offset alignment bugs,
reset-value overflows, duplicate names, and verifies C vendor
``#define PERIPH_REG_FIELD`` / ``_Pos`` / ``_Msk`` / ``PERIPH_BASE`` macros
against the SVD without regex guesswork or ``eval()``.
"""

from __future__ import annotations

import ast
import operator
import re
from typing import Dict, List, Optional

from .parser import SvdDevice

_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.LShift: operator.lshift,
    ast.RShift: operator.rshift,
    ast.BitOr: operator.or_,
    ast.BitAnd: operator.and_,
    ast.BitXor: operator.xor,
    ast.Mult: operator.mul,
}


def safe_c_int_expr(expr: str, env: Optional[Dict[str, int]] = None, _depth: int = 0) -> int | None:
    """Safely evaluate integer C constant expressions like ``(3UL << POS) | 0x1U``."""
    if _depth > 16:
        return None
    s = re.sub(r"/\*.*?\*/", "", expr).strip()
    if not s:
        return None
    # Remove C casts like ((uint32_t)...) / (unsigned long) and integer U/UL/ULL suffixes
    s = re.sub(
        r"\(\s*(?:(?:unsigned|signed)\s+)?(?:uint\d+_t|int\d+_t|long(?:\s+long)?|int|short|char|size_t)\s*\)",
        "",
        s,
    )
    s = re.sub(r"(?<=[0-9A-Fa-f])[UuLl]+\b", "", s)
    try:
        node = ast.parse(s, mode="eval").body
    except SyntaxError:
        return None

    def ev(n: ast.AST) -> int:
        if isinstance(n, ast.Constant) and isinstance(n.value, int) and not isinstance(n.value, bool):
            return int(n.value)
        if isinstance(n, ast.Name) and env is not None and n.id in env:
            return int(env[n.id])
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.Invert):
            return ~ev(n.operand) & 0xFFFFFFFFFFFFFFFF
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
            return -ev(n.operand)
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.UAdd):
            return +ev(n.operand)
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.left), ev(n.right))
        raise ValueError("Unsupported C macro node")

    try:
        return ev(node)
    except (ValueError, OverflowError):
        return None


def _strip_c_comments_and_join(header_text: str) -> List[str]:
    # Strip /* ... */ block comments while preserving line structure, then join '\' continuations
    no_block = re.sub(r"/\*.*?\*/", " ", header_text, flags=re.DOTALL)
    joined: List[str] = []
    buf = ""
    for raw in no_block.splitlines():
        line = raw.split("//", 1)[0]
        if line.rstrip().endswith("\\"):
            buf += line.rstrip()[:-1] + " "
        else:
            joined.append(buf + line)
            buf = ""
    if buf:
        joined.append(buf)
    return joined


def parse_c_header_defines(header_text: str) -> Dict[str, int]:
    defines: Dict[str, int] = {}
    for line in _strip_c_comments_and_join(header_text):
        m = re.match(r"^\s*#\s*define\s+([A-Za-z_][A-Za-z0-9_]*)(?!\()\s+(.+)$", line)
        if not m:
            continue
        name, val_expr = m.group(1), m.group(2).strip()
        val = safe_c_int_expr(val_expr, env=defines)
        if val is not None:
            defines[name] = val
    return defines


def lint_svd(dev: SvdDevice) -> List[str]:
    issues: List[str] = []
    seen_periphs: set[str] = set()
    for p in dev.peripherals:
        if p.name in seen_periphs:
            issues.append(f"Duplicate peripheral name {p.name!r}")
        seen_periphs.add(p.name)

        seen_offsets: Dict[int, str] = {}
        seen_reg_names: set[str] = set()
        reg_names = {r.name for r in p.registers}

        for r in p.registers:
            if r.name in seen_reg_names:
                issues.append(f"{p.name}: duplicate register name {r.name!r}")
            seen_reg_names.add(r.name)

            if r.size_bits not in (8, 16, 32, 64):
                issues.append(f"{p.name}.{r.name}: unsupported register size {r.size_bits} bits (expected 8/16/32/64)")
                continue

            align = max(1, r.size_bits // 8)
            if r.offset % align != 0:
                issues.append(f"{p.name}.{r.name}: offset 0x{r.offset:X} unaligned for {r.size_bits}-bit register")

            if r.alternate_register:
                if r.alternate_register not in reg_names:
                    issues.append(
                        f"{p.name}.{r.name}: alternateRegister {r.alternate_register!r} not found in {p.name}"
                    )
            else:
                if r.offset in seen_offsets:
                    issues.append(
                        f"{p.name}: duplicate register offset 0x{r.offset:X} ({seen_offsets[r.offset]} & {r.name})"
                    )
                seen_offsets[r.offset] = r.name

            max_reg_val = (1 << r.size_bits) - 1
            if r.reset_value < 0 or r.reset_value > max_reg_val:
                issues.append(
                    f"{p.name}.{r.name}: resetValue 0x{r.reset_value:X} exceeds {r.size_bits}-bit width"
                )

            used_bits = 0
            seen_fields: set[str] = set()
            for f in r.fields:
                if f.name in seen_fields:
                    issues.append(f"{p.name}.{r.name}: duplicate field name {f.name!r}")
                seen_fields.add(f.name)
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
    """Compare CMSIS-style C ``PERIPH_BASE``, ``PERIPH_REG_ADDR``, and ``PERIPH_REG_FIELD[_Pos|_Msk]`` defines."""
    defs = parse_c_header_defines(header_text)
    issues: List[str] = []
    for p in dev.peripherals:
        base_macro = f"{p.name}_BASE"
        if base_macro in defs and defs[base_macro] != p.base_address:
            issues.append(
                f"Header mismatch on {base_macro}: header=0x{defs[base_macro]:X}, svd=0x{p.base_address:X}"
            )
        for r in p.registers:
            reg_mask = (1 << r.size_bits) - 1
            addr_macro = f"{p.name}_{r.name}_ADDR"
            if addr_macro in defs and defs[addr_macro] != p.base_address + r.offset:
                issues.append(
                    f"Header mismatch on {addr_macro}: header=0x{defs[addr_macro]:X}, svd=0x{p.base_address + r.offset:X}"
                )
            for f in r.fields:
                prefix = f"{p.name}_{r.name}_{f.name}"
                expected_msk = f.mask & reg_mask
                if prefix + "_Pos" in defs and defs[prefix + "_Pos"] != f.lsb:
                    issues.append(
                        f"Header mismatch on {prefix}_Pos: header={defs[prefix + '_Pos']}, svd={f.lsb}"
                    )
                if prefix + "_Msk" in defs and (defs[prefix + "_Msk"] & reg_mask) != expected_msk:
                    issues.append(
                        f"Header mismatch on {prefix}_Msk: header=0x{defs[prefix + '_Msk'] & reg_mask:X}, svd=0x{expected_msk:X}"
                    )
                if prefix in defs and (defs[prefix] & reg_mask) != expected_msk:
                    issues.append(
                        f"Header mismatch on {prefix}: header=0x{defs[prefix] & reg_mask:X}, svd=0x{expected_msk:X}"
                    )
    return issues
