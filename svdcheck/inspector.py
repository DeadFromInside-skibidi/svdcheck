"""
svdcheck.inspector — SVD Device Explorer & Unified Verification Helper
======================================================================
"""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

from .lint import lint_svd, parse_c_header_defines, verify_header_against_svd
from .parser import SvdDevice, SvdError, SvdRegister, parse_svd


def format_register_bitfields(reg: SvdRegister) -> str:
    """Return a readable bitfield breakdown for *reg* sorted MSB to LSB."""
    lines: List[str] = [
        f"{reg.name}  offset=0x{reg.offset:04X}  size={reg.size_bits}-bit  "
        f"reset=0x{reg.reset_value:08X}  ({reg.access})"
    ]
    if not reg.fields:
        lines.append("  (no fields defined)")
        return "\n".join(lines)
    for f in sorted(reg.fields, key=lambda x: x.lsb, reverse=True):
        msb = f.lsb + f.width - 1
        rng = f"[{msb}:{f.lsb}]" if f.width > 1 else f"[{f.lsb}]"
        lines.append(f"  {rng:<8} {f.name:<18} mask=0x{f.mask:08X} ({f.access})")
    return "\n".join(lines)


def inspect_target(path: str, peripheral: Optional[str] = None) -> Dict[str, Any]:
    """Inspect a CMSIS-SVD file or C header ``#define`` file."""
    abs_path = os.path.abspath(path)
    if not os.path.isfile(abs_path):
        raise FileNotFoundError(f"File not found: {path}")
    ext = os.path.splitext(abs_path)[1].lower()
    with open(abs_path, "r", encoding="utf-8-sig", errors="replace") as fh:
        text = fh.read()

    if ext in (".h", ".hpp") and not text.lstrip().startswith("<"):
        defs = parse_c_header_defines(text)
        return {
            "kind": "c_header",
            "path": abs_path,
            "define_count": len(defs),
            "defines": {k: f"0x{v:X}" for k, v in sorted(defs.items())},
        }

    dev: SvdDevice = parse_svd(text)
    d = dev.to_dict()
    if peripheral:
        want = peripheral.lower()
        d["peripherals"] = [p for p in d["peripherals"] if p["name"].lower() == want]
        if not d["peripherals"]:
            raise SvdError(f"Peripheral {peripheral!r} not found in {dev.name}")
    d.update({"kind": "svd", "path": abs_path})
    return d


def verify_target(svd_path: str, header_path: Optional[str] = None) -> Dict[str, Any]:
    """Run SVD lint (and optional C header verification) without raising on errors."""
    abs_svd = os.path.abspath(svd_path)
    issues: List[str] = []
    warnings: List[str] = []
    dev_name = ""
    periph_count = 0
    try:
        with open(abs_svd, "r", encoding="utf-8-sig") as fh:
            dev = parse_svd(fh.read())
        dev_name = dev.name
        periph_count = len(dev.peripherals)
        warnings.extend(dev.warnings)
        issues.extend(lint_svd(dev))
        if header_path is not None:
            with open(header_path, "r", encoding="utf-8-sig") as fh:
                issues.extend(verify_header_against_svd(dev, fh.read()))
    except (OSError, ValueError) as exc:
        issues.append(str(exc))

    return {
        "ok": len(issues) == 0,
        "device": dev_name,
        "peripherals": periph_count,
        "svd": abs_svd,
        "header": os.path.abspath(header_path) if header_path else None,
        "issues": issues,
        "warnings": warnings,
    }
