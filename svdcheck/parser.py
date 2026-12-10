"""
svdcheck.parser — CMSIS-SVD XML Device, Peripheral, Register & Field Parser
===========================================================================
Supports ``bitOffset``/``bitWidth``, ``lsb``/``msb``, ``[msb:lsb]``, and
peripheral ``derivedFrom`` inheritance.
"""

from __future__ import annotations

import copy
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Dict, List, Optional


def _int(val: Optional[str], default: int = 0) -> int:
    if val is None or not val.strip():
        return default
    s = val.strip()
    if s.startswith("#"):
        return int(s[1:], 2)
    return int(s, 0)


def _txt(el: Optional[ET.Element], tag: str, default: str = "") -> str:
    if el is None:
        return default
    ch = el.find(tag)
    return ch.text.strip() if (ch is not None and ch.text) else default


@dataclass
class SvdField:
    name: str
    lsb: int
    width: int
    access: str = "read-write"
    description: str = ""

    @property
    def mask(self) -> int:
        return ((1 << self.width) - 1) << self.lsb


@dataclass
class SvdRegister:
    name: str
    offset: int
    size_bits: int = 32
    reset_value: int = 0
    access: str = "read-write"
    fields: List[SvdField] = field(default_factory=list)


@dataclass
class SvdPeripheral:
    name: str
    base_address: int
    registers: List[SvdRegister] = field(default_factory=list)
    group_name: str = ""


@dataclass
class SvdDevice:
    name: str
    peripherals: List[SvdPeripheral] = field(default_factory=list)


def parse_svd(xml_text: str) -> SvdDevice:
    root = ET.fromstring(xml_text)
    dev_name = _txt(root, "name", "Device")
    def_size = _int(_txt(root, "size"), 32)
    def_reset = _int(_txt(root, "resetValue"), 0)

    by_name: Dict[str, SvdPeripheral] = {}
    periphs: List[SvdPeripheral] = []
    for p_el in root.findall("./peripherals/peripheral"):
        pname = _txt(p_el, "name")
        base_addr = _int(_txt(p_el, "baseAddress"))
        derived = p_el.attrib.get("derivedFrom")
        regs: List[SvdRegister] = []
        if derived and derived in by_name:
            regs = copy.deepcopy(by_name[derived].registers)
        p_size = _int(_txt(p_el, "size"), def_size)
        p_reset = _int(_txt(p_el, "resetValue"), def_reset)
        for r_el in p_el.findall("./registers/register"):
            rname = _txt(r_el, "name")
            roff = _int(_txt(r_el, "addressOffset"))
            rsize = _int(_txt(r_el, "size"), p_size)
            rreset = _int(_txt(r_el, "resetValue"), p_reset)
            racc = _txt(r_el, "access", "read-write")
            fields: List[SvdField] = []
            for f_el in r_el.findall("./fields/field"):
                fname = _txt(f_el, "name")
                facc = _txt(f_el, "access", racc)
                fdesc = _txt(f_el, "description", "")
                br = _txt(f_el, "bitRange")
                if br:
                    m = re.match(r"\[(\d+):(\d+)\]", br)
                    if not m:
                        raise ValueError(f"Invalid bitRange {br!r} on {pname}.{rname}.{fname}")
                    msb, lsb = int(m.group(1)), int(m.group(2))
                    width = msb - lsb + 1
                elif f_el.find("lsb") is not None and f_el.find("msb") is not None:
                    lsb = _int(_txt(f_el, "lsb"))
                    msb = _int(_txt(f_el, "msb"))
                    width = msb - lsb + 1
                else:
                    lsb = _int(_txt(f_el, "bitOffset"))
                    width = _int(_txt(f_el, "bitWidth"), 1)
                fields.append(SvdField(fname, lsb, width, facc, fdesc))
            regs.append(SvdRegister(rname, roff, rsize, rreset, racc, fields))
        per = SvdPeripheral(pname, base_addr, regs, _txt(p_el, "groupName", ""))
        by_name[pname] = per
        periphs.append(per)
    return SvdDevice(dev_name, periphs)
