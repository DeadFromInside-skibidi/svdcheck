<div align="center">

# 🧠 SVDCheck

### Static CMSIS-SVD Register Map Linter, C `#define` Cross-Verifier & C23/Rust/Zig Codegen

*Catch overlapping MCU register bitfields, width overflows, and wrong shift macros like `(1U << 13)` vs `(3U << 12)` in vendor C headers — plus emit typed C23, Rust, and Zig peripheral bindings*

[![CI](https://github.com/DeadFromInside-skibidi/svdcheck/actions/workflows/ci.yml/badge.svg)](https://github.com/DeadFromInside-skibidi/svdcheck/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://python.org)
[![MCU & Register Maps](https://img.shields.io/badge/Domain-CMSIS--SVD%20%2F%20C%20%2F%20Rust%20%2F%20Zig-8957e5)](#)
[![Zero Dependencies](https://img.shields.io/badge/Dependencies-Pure%20Stdlib-2ea44f)](#)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

[Plain-English Guide](#-plain-english-guide) · [Why SVDCheck?](#-why-svdcheck) · [Architecture](#-architecture-explained) · [Core Logic](#-core-logic-explained) · [How to Use](#-how-to-use) · [CLI Reference](#-cli-reference) · [CI Recipe](#-github-actions-ci-recipe) · [FAQ](#-troubleshooting--faq)

</div>

---

## 🌍 Plain-English Guide

Every microcontroller chip (STM32, nRF52, RP2040, ESP32) controls pins, clocks, and timers by reading and writing 32-bit hardware registers where tiny ranges of bits control specific switches. Chip vendors describe these switches in huge **`.svd` XML files**, and embedded devs either hand-type C `#define` bit-shift constants like `(1U << 13)` from PDFs or generate header files — where a single off-by-one shift or overlapping bitmask silently breaks clocks or wipes unrelated pins without raising any compiler error.

**SVDCheck** inspects `.svd` hardware files statically in pure Python: it catches any overlapping or out-of-bounds bitfields inside registers, parses vendor C `#define` headers safely (evaluating shift/OR expressions without `eval()`), proves mathematically that C header bit positions and masks match the `.svd`, and generates clean typed register bindings for **C23**, **Rust**, and **Zig** (`packed struct(u32)`).

---

## 💡 Why SVDCheck?

| Hand-Typed Vendor C Macros | SVDCheck |
|---|---|
| Silent `(1U << 13)` vs `(3U << 12)` typos compile cleanly in C and corrupt hardware | Safely parses C `#define` shifts/masks via AST and proves equality with `.svd` bitfields |
| Broken vendor `.svd` files sometimes define overlapping fields or >32-bit widths | Bitmask intersection & width bounds checks reject buggy `.svd` specs (`exit 1`) |
| Separate vendor generators needed for C, Rust, or Zig | Single CLI emits C23 `_Pos`/`_Msk`, Rust modules, or Zig 32-bit `packed struct(u32)` |

---

## 🏗️ Architecture Explained

```mermaid
flowchart LR
    SVD["mcu.svd (CMSIS-SVD)"] --> PAR["svdcheck.parser<br/>derivedFrom + [msb:lsb] /<br/>lsb/msb / bitOffset"]
    PAR -->|validate| LINT["svdcheck.lint<br/>Bitmask Overlap, Width,<br/>&amp; Offset Alignment"]
    HDR["vendor_regs.h"] -->|verify-header| AST["svdcheck.lint<br/>Safe AST C Expression Evaluator<br/>_Pos / _Msk Match Check"]
    PAR -->|codegen| GEN["svdcheck.codegen<br/>C23 · Rust · Zig packed struct"]
```

| Module | Responsibility |
|---|---|
| `svdcheck/parser.py` | CMSIS-SVD XML parser resolving `<peripheral derivedFrom="...">` inheritance and `[msb:lsb]` / `lsb`+`msb` / `bitOffset`+`bitWidth` |
| `svdcheck/lint.py` | Bitmask overlap/overflow/alignment linter + AST-based safe C preprocessor expression evaluator cross-checking `#define` headers against `.svd` |
| `svdcheck/codegen.py` | Emits C23 `#define` `_ADDR`/`_Pos`/`_Msk`, Rust `pub mod` constants, and Zig bit-exact `packed struct(u32)` with auto-computed `_reserved` padding |
| `svdcheck/__main__.py` | CLI entrypoint (`validate`, `verify-header`, `codegen`) |

---

## ⚙️ Core Logic Explained

1. **Unified Bitfield Normalization (`svdcheck.parser`)**: Converts all three CMSIS-SVD field formats (`bitRange="[14:12]"`, `<lsb>/<msb>`, and `<bitOffset>/<bitWidth>`) plus `#binary` constants into canonical `(lsb, width)` integers and computes `mask = ((1 << width) - 1) << lsb`.
2. **Safe AST C Macro Evaluation (`svdcheck.lint`)**: Rather than calling Python `eval()`, `safe_c_int_expr()` strips C comments, casts like `(uint32_t)`, and `U`/`UL`/`ULL` suffixes, parses the constant arithmetic tree via `ast.parse(..., mode="eval")`, and evaluates only explicit integer bitwise ops (`<<`, `>>`, `|`, `&`, `^`, `~`, `+`, `-`). Every `<PERIPH>_<REG>_<FIELD>_Pos`, `_Msk`, or full macro is then compared against the `.svd` bitmask.
3. **Zero-Gap Zig `packed struct(u32)` Emission (`svdcheck.codegen`)**: Walks fields sorted ascending by `lsb`, inserts exact `_reserved_N: uK = 0` filler bits whenever gaps exist between fields or up to bit `32`, ensuring compile-time bit-size verification in Zig.

---

## 🚀 How to Use

```powershell
pip install git+https://github.com/DeadFromInside-skibidi/svdcheck

# 1. Validate a CMSIS-SVD file for overlapping or overflowed fields
svdcheck validate stm32f4.svd

# 2. Prove a vendor C header matches the official .svd bitfields
svdcheck verify-header stm32f4.svd stm32f4_regs.h

# 3. Generate typed C23, Rust, or Zig bindings
svdcheck codegen stm32f4.svd --lang c -o regs.h
svdcheck codegen stm32f4.svd --lang rust -o regs.rs
svdcheck codegen stm32f4.svd --lang zig -o regs.zig
```

<details>
<summary>📋 Sample Output (<code>svdcheck validate</code> &amp; Zig <code>codegen</code>)</summary>

```zig
// Generated by svdcheck for STM32Demo

pub const RCC = struct {
    pub const BASE: usize = 0x40021000;
    pub const CR = packed struct(u32) {
        hsion: u1,
        _reserved_0: u11 = 0,
        ppre: u3,
        _reserved_1: u1 = 0,
        hseon: u1,
        _reserved_end: u15 = 0,
    };
};
```

</details>

---

## 📖 CLI Reference

| Command | Options | Purpose |
|---|---|---|
| `svdcheck validate <svd>` | — | Check register offset alignment, duplicate offsets, bit width & sibling overlaps (exits `1` on error) |
| `svdcheck verify-header <svd> <header.h>` | — | Validate SVD and cross-verify `#define PERIPH_REG_FIELD[_Pos\|_Msk]` constants |
| `svdcheck codegen <svd>` | `--lang <c\|rust\|zig>`, `-o <out>` | Generate C23, Rust, or Zig register bindings |

---

## 🤖 GitHub Actions CI Recipe

```yaml
- name: Gate MCU firmware headers against CMSIS-SVD
  run: |
    pip install git+https://github.com/DeadFromInside-skibidi/svdcheck
    svdcheck validate hardware/mcu.svd
    svdcheck verify-header hardware/mcu.svd include/mcu_regs.h
```

---

## 🧪 Development & Testing

```powershell
git clone https://github.com/DeadFromInside-skibidi/svdcheck
cd svdcheck
pip install -e .
python -m unittest discover -s tests -v
```

## 📄 License

[MIT](LICENSE)
