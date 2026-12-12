"""Offline tests for svdcheck (SVD linting, C header cross-check, C/Rust/Zig codegen, CLI, GUI)."""

from __future__ import annotations

import io
import json
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout

from svdcheck.__main__ import main as cli_main
from svdcheck.codegen import emit_c23, emit_rust, emit_zig
from svdcheck.inspector import format_register_bitfields, inspect_target, verify_target
from svdcheck.lint import lint_svd, parse_c_header_defines, verify_header_against_svd
from svdcheck.parser import SvdError, parse_svd

SAMPLE_SVD = """<device>
  <name>STM32Demo</name>
  <peripherals>
    <peripheral>
      <name>RCC</name>
      <baseAddress>0x40021000</baseAddress>
      <registers>
        <register>
          <name>CR</name>
          <addressOffset>0x00</addressOffset>
          <size>32</size>
          <fields>
            <field><name>HSION</name><bitOffset>0</bitOffset><bitWidth>1</bitWidth></field>
            <field><name>PPRE</name><bitRange>[14:12]</bitRange></field>
            <field><name>HSEON</name><lsb>16</lsb><msb>16</msb></field>
          </fields>
        </register>
      </registers>
    </peripheral>
  </peripherals>
</device>
"""


class TestSvdCheck(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="svdcheck_test_")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_valid_svd_header_verify_and_codegen(self):
        dev = parse_svd(SAMPLE_SVD)
        self.assertEqual(lint_svd(dev), [])
        # Chained CMSIS-style macros, line continuations, and block comments
        good_h = """
        #define RCC_BASE          0x40021000UL
        #define RCC_CR_HSION_Pos  (0U)
        #define RCC_CR_HSION_Msk  (1UL << RCC_CR_HSION_Pos)
        #define RCC_CR_HSION      RCC_CR_HSION_Msk /* alias */
        #define RCC_CR_PPRE       (0x7UL \\
                                   << 12)
        #define RCC_CR_HSEON      (1U << 16)
        """
        self.assertEqual(verify_header_against_svd(dev, good_h), [])

        bad_h = (
            "#define RCC_BASE 0x40029999UL\n"
            "#define RCC_CR_HSEON_Pos 13\n"
            "#define RCC_CR_HSEON_Msk (1U << RCC_CR_HSEON_Pos)\n"
            "#define RCC_CR_PPRE (3U << 12)\n"
        )
        mismatches = verify_header_against_svd(dev, bad_h)
        self.assertEqual(len(mismatches), 4)

        rust_code = emit_rust(dev)
        self.assertIn("pub mod rcc", rust_code)
        self.assertIn("pub const HSEON_SHIFT: u32 = 16;", rust_code)
        self.assertIn("packed struct(u32)", emit_zig(dev))
        self.assertIn("#define RCC_CR_PPRE_Msk (0x00007000UL)", emit_c23(dev))

    def test_clusters_dim_arrays_alternate_reg_and_namespaces(self):
        svd = """<?xml version="1.0" encoding="utf-8"?>
<device xmlns="http://example.com/cmsis-svd">
  <name>DMA_MCU</name>
  <peripherals>
    <peripheral>
      <name>DMA1</name>
      <baseAddress>0x40020000</baseAddress>
      <size>16</size>
      <registers>
        <register>
          <name>STATUS</name>
          <addressOffset>0x00</addressOffset>
          <fields>
            <field><name>TYPE</name><bitOffset>0</bitOffset><bitWidth>2</bitWidth></field>
          </fields>
        </register>
        <register>
          <name>STATUS_ALT</name>
          <addressOffset>0x00</addressOffset>
          <alternateRegister>STATUS</alternateRegister>
          <fields>
            <field><name>RAW</name><bitOffset>0</bitOffset><bitWidth>16</bitWidth></field>
          </fields>
        </register>
        <cluster>
          <name>CH%s</name>
          <addressOffset>0x10</addressOffset>
          <dim>2</dim>
          <dimIncrement>0x10</dimIncrement>
          <dimIndex>A,B</dimIndex>
          <register>
            <name>CTRL</name>
            <addressOffset>0x00</addressOffset>
            <size>64</size>
            <fields>
              <field><name>EN%s</name><bitOffset>0</bitOffset><bitWidth>1</bitWidth><dim>2</dim><dimIncrement>1</dimIncrement></field>
              <field><name>HIGH</name><bitOffset>40</bitOffset><bitWidth>8</bitWidth></field>
            </fields>
          </register>
        </cluster>
      </registers>
    </peripheral>
    <peripheral derivedFrom="DMA1">
      <name>DMA2</name>
      <baseAddress>0x40020400</baseAddress>
    </peripheral>
  </peripherals>
</device>
"""
        dev = parse_svd(svd)
        self.assertEqual(lint_svd(dev), [])
        self.assertEqual(len(dev.peripherals), 2)
        dma2_regs = {r.name: r for r in dev.peripherals[1].registers}
        self.assertIn("CHA_CTRL", dma2_regs)
        self.assertIn("CHB_CTRL", dma2_regs)
        self.assertEqual(dma2_regs["CHB_CTRL"].offset, 0x20)

        # Zig must honor 16-bit and 64-bit register widths and escape 'type' keyword
        zig = emit_zig(dev)
        self.assertIn("packed struct(u16)", zig)
        self.assertIn("packed struct(u64)", zig)
        self.assertIn('@"type": u2,', zig)
        rust = emit_rust(dev)
        self.assertIn("pub const HIGH_MASK: u64 = 0x0000FF0000000000;", rust)

    def test_catches_svd_overlap_width_overflow_and_bad_xml(self):
        bad_svd = SAMPLE_SVD.replace(
            "<lsb>16</lsb><msb>16</msb>",
            "<lsb>13</lsb><msb>35</msb>",
        )
        dev = parse_svd(bad_svd)
        self.assertTrue(lint_svd(dev))

        # Overlapping fields inside same register must fail lint AND fail Zig packed emission
        ov_svd = SAMPLE_SVD.replace(
            "<lsb>16</lsb><msb>16</msb>",
            "<lsb>13</lsb><msb>15</msb>",
        )
        ov_dev = parse_svd(ov_svd)
        self.assertTrue(lint_svd(ov_dev))
        with self.assertRaises(ValueError):
            emit_zig(ov_dev)

        with self.assertRaises(SvdError):
            parse_svd("<device><broken")

    def test_inspector_cli_json_and_gui_import(self):
        svd_path = os.path.join(self.tmp, "mcu.svd")
        hdr_path = os.path.join(self.tmp, "mcu.h")
        out_zig = os.path.join(self.tmp, "regs.zig")
        with open(svd_path, "w", encoding="utf-8") as fh:
            fh.write(SAMPLE_SVD)
        with open(hdr_path, "w", encoding="utf-8") as fh:
            fh.write("#define RCC_CR_HSION_Pos 0U\n#define RCC_CR_HSION_Msk (1UL << RCC_CR_HSION_Pos)\n")

        self.assertIn("HSEON", format_register_bitfields(parse_svd(SAMPLE_SVD).peripherals[0].registers[0]))
        ins = inspect_target(svd_path, peripheral="RCC")
        self.assertEqual(ins["kind"], "svd")
        self.assertEqual(len(ins["peripherals"]), 1)
        self.assertTrue(verify_target(svd_path, hdr_path)["ok"])

        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli_main(["verify-header", svd_path, hdr_path, "--json"])
        self.assertEqual(rc, 0)
        self.assertTrue(json.loads(buf.getvalue())["ok"])

        with redirect_stdout(io.StringIO()):
            rc2 = cli_main(["codegen", svd_path, "--lang", "zig", "-o", out_zig])
        self.assertEqual(rc2, 0)
        self.assertTrue(os.path.isfile(out_zig))

        # Bad SVD fails validate with exit code 1
        bad_path = os.path.join(self.tmp, "bad.svd")
        with open(bad_path, "w", encoding="utf-8") as fh:
            fh.write("<device><broken")
        with redirect_stdout(io.StringIO()):
            self.assertEqual(cli_main(["validate", bad_path, "--json"]), 1)

        # Standalone parse_c_header_defines sanity
        self.assertEqual(parse_c_header_defines("#define A (1U << 4)\n#define B (A | 1)\n")["B"], 17)

        import svdcheck.gui as gui_mod

        self.assertTrue(callable(gui_mod.launch_gui))


if __name__ == "__main__":
    unittest.main()
