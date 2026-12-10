"""Offline tests for svdcheck (SVD linting, C header cross-check, C/Rust/Zig codegen)."""

from __future__ import annotations

import unittest

from svdcheck.codegen import emit_c23, emit_rust, emit_zig
from svdcheck.lint import lint_svd, verify_header_against_svd
from svdcheck.parser import parse_svd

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
    def test_valid_svd_header_verify_and_codegen(self):
        dev = parse_svd(SAMPLE_SVD)
        self.assertEqual(lint_svd(dev), [])
        good_h = """
        #define RCC_CR_HSION_Pos (0U)
        #define RCC_CR_HSION_Msk (1UL << 0)
        #define RCC_CR_PPRE      (0x7UL << 12)
        #define RCC_CR_HSEON     (1U << 16)
        """
        self.assertEqual(verify_header_against_svd(dev, good_h), [])

        bad_h = "#define RCC_CR_HSEON (1U << 13)\n#define RCC_CR_PPRE (3U << 12)\n"
        mismatches = verify_header_against_svd(dev, bad_h)
        self.assertEqual(len(mismatches), 2)

        rust_code = emit_rust(dev)
        self.assertIn("pub mod rcc", rust_code)
        self.assertIn("pub const HSEON_SHIFT: u32 = 16;", rust_code)
        self.assertIn("packed struct(u32)", emit_zig(dev))
        self.assertIn("#define RCC_CR_PPRE_Msk (0x00007000UL)", emit_c23(dev))

    def test_catches_svd_overlap_and_width_overflow(self):
        bad_svd = SAMPLE_SVD.replace(
            "<lsb>16</lsb><msb>16</msb>",
            "<lsb>13</lsb><msb>35</msb>",
        )
        dev = parse_svd(bad_svd)
        self.assertTrue(lint_svd(dev))


if __name__ == "__main__":
    unittest.main()
