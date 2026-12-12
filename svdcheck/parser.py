"""
svdcheck.parser — CMSIS-SVD XML Device, Peripheral, Register & Field Parser
===========================================================================
Supports ``bitOffset``/``bitWidth``, ``lsb``/``msb``, ``[msb:lsb]``,
``<dim>``/``<dimIncrement>``/``<dimIndex>`` arrays, ``<cluster>`` nesting,
``<alternateRegister>``, and ``derivedFrom`` inheritance.
"""

from __future__ import annotations

import copy
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


class SvdError(ValueError):
    """Raised when a CMSIS-SVD XML file is malformed or invalid."""


def _strip_ns(tag: str) -> str:
    return tag.split("}", 1)[1] if "}" in tag else tag


def _strip_all_namespaces(root: ET.Element) -> ET.Element:
    for el in root.iter():
        el.tag = _strip_ns(el.tag)
    return root


def _int(val: Optional[str], default: int = 0) -> int:
    if val is None or not val.strip():
        return default
    s = val.strip()
    if s.startswith("#"):
        # CMSIS-SVD binary literals may include 'x'/'X' don't-care bits in reset/mask values; treat x as 0
        bits = s[1:].replace("_", "").lower().replace("x", "0")
        return int(bits or "0", 2)
    return int(s, 0)


def _txt(el: Optional[ET.Element], tag: str, default: str = "") -> str:
    if el is None:
        return default
    ch = el.find(tag)
    return ch.text.strip() if (ch is not None and ch.text) else default


def _expand_dim_indices(dim: int, dim_index: str) -> List[str]:
    if not dim_index:
        return [str(i) for i in range(dim)]
    idx_s = dim_index.strip()
    if "," in idx_s:
        parts = [p.strip() for p in idx_s.split(",") if p.strip()]
        if len(parts) == dim:
            return parts
    m_num = re.fullmatch(r"(\d+)-(\d+)", idx_s)
    if m_num:
        a, b = int(m_num.group(1)), int(m_num.group(2))
        if b >= a and (b - a + 1) == dim:
            return [str(i) for i in range(a, b + 1)]
    m_alpha = re.fullmatch(r"([A-Za-z])-([A-Za-z])", idx_s)
    if m_alpha:
        a, b = ord(m_alpha.group(1)), ord(m_alpha.group(2))
        if b >= a and (b - a + 1) == dim:
            return [chr(c) for c in range(a, b + 1)]
    return [str(i) for i in range(dim)]


def _subst_dim_name(pattern: str, idx: str) -> str:
    if "%s" in pattern:
        return pattern.replace("%s", idx)
    return f"{pattern}{idx}"


@dataclass
class SvdField:
    name: str
    lsb: int
    width: int
    access: str = "read-write"
    description: str = ""

    @property
    def mask(self) -> int:
        if self.width <= 0 or self.lsb < 0:
            return 0
        return ((1 << self.width) - 1) << self.lsb

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "lsb": self.lsb,
            "msb": self.lsb + self.width - 1,
            "width": self.width,
            "mask": self.mask,
            "access": self.access,
        }


@dataclass
class SvdRegister:
    name: str
    offset: int
    size_bits: int = 32
    reset_value: int = 0
    access: str = "read-write"
    fields: List[SvdField] = field(default_factory=list)
    alternate_register: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "offset": self.offset,
            "size_bits": self.size_bits,
            "reset_value": self.reset_value,
            "access": self.access,
            "alternate_register": self.alternate_register or None,
            "fields": [f.to_dict() for f in self.fields],
        }


@dataclass
class SvdPeripheral:
    name: str
    base_address: int
    registers: List[SvdRegister] = field(default_factory=list)
    group_name: str = ""
    size_bits: int = 32
    reset_value: int = 0
    access: str = "read-write"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "base_address": self.base_address,
            "group_name": self.group_name,
            "registers": [r.to_dict() for r in self.registers],
        }


@dataclass
class SvdDevice:
    name: str
    peripherals: List[SvdPeripheral] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "peripheral_count": len(self.peripherals),
            "register_count": sum(len(p.registers) for p in self.peripherals),
            "field_count": sum(len(r.fields) for p in self.peripherals for r in p.registers),
            "warnings": list(self.warnings),
            "peripherals": [p.to_dict() for p in self.peripherals],
        }


def _parse_fields(
    r_el: ET.Element,
    pname: str,
    rname: str,
    racc: str,
) -> List[SvdField]:
    fields: List[SvdField] = []
    by_fname: Dict[str, SvdField] = {}
    for f_el in r_el.findall("./fields/field"):
        fname_pat = _txt(f_el, "name")
        fderived = f_el.attrib.get("derivedFrom")
        base_f = by_fname.get(fderived) if fderived else None
        facc = _txt(f_el, "access", base_f.access if base_f else racc)
        fdesc = _txt(f_el, "description", base_f.description if base_f else "")

        br = _txt(f_el, "bitRange")
        if br:
            m = re.match(r"\[(\d+):(\d+)\]", br)
            if not m:
                raise SvdError(f"Invalid bitRange {br!r} on {pname}.{rname}.{fname_pat}")
            msb, lsb = int(m.group(1)), int(m.group(2))
            width = msb - lsb + 1
        elif f_el.find("lsb") is not None and f_el.find("msb") is not None:
            lsb = _int(_txt(f_el, "lsb"))
            msb = _int(_txt(f_el, "msb"))
            width = msb - lsb + 1
        elif f_el.find("bitOffset") is not None:
            lsb = _int(_txt(f_el, "bitOffset"))
            width = _int(_txt(f_el, "bitWidth"), base_f.width if base_f else 1)
        elif base_f is not None:
            lsb = base_f.lsb
            width = base_f.width
        else:
            lsb = 0
            width = _int(_txt(f_el, "bitWidth"), 1)

        dim_s = _txt(f_el, "dim")
        if dim_s:
            dim = _int(dim_s)
            inc = _int(_txt(f_el, "dimIncrement"), width)
            indices = _expand_dim_indices(dim, _txt(f_el, "dimIndex"))
            for i, idx in enumerate(indices):
                nm = _subst_dim_name(fname_pat, idx)
                fld = SvdField(nm, lsb + i * inc, width, facc, fdesc)
                by_fname[nm] = fld
                fields.append(fld)
        else:
            fld = SvdField(fname_pat, lsb, width, facc, fdesc)
            by_fname[fname_pat] = fld
            fields.append(fld)
    return fields


def _parse_register_container(
    container_el: ET.Element,
    pname: str,
    p_size: int,
    p_reset: int,
    p_acc: str,
    base_offset: int,
    name_prefix: str,
    by_rname: Dict[str, SvdRegister],
    warnings: List[str],
) -> List[SvdRegister]:
    out: List[SvdRegister] = []
    for child in container_el:
        tag = _strip_ns(child.tag)
        if tag == "register":
            rname_pat = _txt(child, "name")
            rderived = child.attrib.get("derivedFrom")
            base_r = by_rname.get(rderived) if rderived else None
            if rderived and base_r is None:
                warnings.append(f"{pname}.{rname_pat}: unresolved register derivedFrom={rderived!r}")
            roff_raw = _txt(child, "addressOffset")
            roff = base_offset + (_int(roff_raw) if roff_raw else (base_r.offset if base_r else 0))
            rsize = _int(_txt(child, "size"), base_r.size_bits if base_r else p_size)
            rreset = _int(_txt(child, "resetValue"), base_r.reset_value if base_r else p_reset)
            racc = _txt(child, "access", base_r.access if base_r else p_acc)
            alt_reg = _txt(child, "alternateRegister", "")
            fields = _parse_fields(child, pname, rname_pat, racc)
            if not fields and base_r is not None:
                fields = copy.deepcopy(base_r.fields)

            dim_s = _txt(child, "dim")
            if dim_s:
                dim = _int(dim_s)
                inc = _int(_txt(child, "dimIncrement"), max(1, rsize // 8))
                indices = _expand_dim_indices(dim, _txt(child, "dimIndex"))
                for i, idx in enumerate(indices):
                    rname = name_prefix + _subst_dim_name(rname_pat, idx)
                    reg = SvdRegister(rname, roff + i * inc, rsize, rreset, racc, copy.deepcopy(fields), alt_reg)
                    by_rname[rname] = reg
                    out.append(reg)
            else:
                rname = name_prefix + rname_pat
                reg = SvdRegister(rname, roff, rsize, rreset, racc, fields, alt_reg)
                by_rname[rname] = reg
                out.append(reg)
        elif tag == "cluster":
            cname_pat = _txt(child, "name")
            coff = base_offset + _int(_txt(child, "addressOffset"))
            c_size = _int(_txt(child, "size"), p_size)
            c_reset = _int(_txt(child, "resetValue"), p_reset)
            c_acc = _txt(child, "access", p_acc)
            dim_s = _txt(child, "dim")
            if dim_s:
                dim = _int(dim_s)
                inc = _int(_txt(child, "dimIncrement"), 0)
                indices = _expand_dim_indices(dim, _txt(child, "dimIndex"))
                for i, idx in enumerate(indices):
                    cprefix = name_prefix + _subst_dim_name(cname_pat, idx) + "_"
                    out.extend(
                        _parse_register_container(
                            child, pname, c_size, c_reset, c_acc, coff + i * inc, cprefix, by_rname, warnings
                        )
                    )
            else:
                cprefix = name_prefix + (f"{cname_pat}_" if cname_pat else "")
                out.extend(
                    _parse_register_container(
                        child, pname, c_size, c_reset, c_acc, coff, cprefix, by_rname, warnings
                    )
                )
    return out


def parse_svd(xml_text: str) -> SvdDevice:
    try:
        root = ET.fromstring(xml_text.lstrip("\ufeff"))
    except ET.ParseError as exc:
        raise SvdError(f"Invalid SVD XML: {exc}") from exc
    _strip_all_namespaces(root)
    if root.tag != "device":
        raise SvdError(f"Expected <device> root element, got <{root.tag}>")

    dev_name = _txt(root, "name", "Device")
    def_size = _int(_txt(root, "size"), 32)
    def_reset = _int(_txt(root, "resetValue"), 0)
    def_acc = _txt(root, "access", "read-write")

    by_name: Dict[str, SvdPeripheral] = {}
    periphs: List[SvdPeripheral] = []
    warnings: List[str] = []

    for p_el in root.findall("./peripherals/peripheral"):
        pname = _txt(p_el, "name")
        if not pname:
            raise SvdError("Encountered <peripheral> without <name>")
        base_addr = _int(_txt(p_el, "baseAddress"))
        derived = p_el.attrib.get("derivedFrom")
        base_p = by_name.get(derived) if derived else None
        if derived and base_p is None:
            warnings.append(f"{pname}: unresolved peripheral derivedFrom={derived!r}")

        p_size = _int(_txt(p_el, "size"), base_p.size_bits if base_p else def_size)
        p_reset = _int(_txt(p_el, "resetValue"), base_p.reset_value if base_p else def_reset)
        p_acc = _txt(p_el, "access", base_p.access if base_p else def_acc)
        p_group = _txt(p_el, "groupName", base_p.group_name if base_p else "")

        regs: List[SvdRegister] = copy.deepcopy(base_p.registers) if base_p else []
        by_rname: Dict[str, SvdRegister] = {r.name: r for r in regs}
        regs_el = p_el.find("./registers")
        if regs_el is not None:
            regs.extend(
                _parse_register_container(regs_el, pname, p_size, p_reset, p_acc, 0, "", by_rname, warnings)
            )

        per = SvdPeripheral(pname, base_addr, regs, p_group, p_size, p_reset, p_acc)
        by_name[pname] = per
        periphs.append(per)

    return SvdDevice(dev_name, periphs, warnings=warnings)
