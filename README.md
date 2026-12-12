<div align="center">

# 🧠 SVDCheck

### Static CMSIS-SVD Register Map Linter, C `#define` Cross-Verifier & C23/Rust/Zig Codegen

*Catch overlapping MCU register bitfields, width overflows, and wrong shift macros like `(1U << 13)` vs `(3U << 12)` in vendor C headers — plus explore bitfields interactively or emit typed C23, Rust, and Zig peripheral bindings*

[![CI](https://github.com/DeadFromInside-skibidi/svdcheck/actions/workflows/ci.yml/badge.svg)](https://github.com/DeadFromInside-skibidi/svdcheck/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://python.org)
[![MCU & Register Maps](https://img.shields.io/badge/Domain-CMSIS--SVD%20%2F%20C%20%2F%20Rust%20%2F%20Zig-8957e5)](#)
[![Zero Dependencies](https://img.shields.io/badge/Dependencies-Pure%20Stdlib-2ea44f)](#)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

[Plain-English Guide](#-plain-english-guide) · [Why SVDCheck?](#-why-svdcheck) · [Architecture](#-architecture-explained) · [Core Logic](#-core-logic-explained) · [How to Use](#-how-to-use) · [Desktop GUI](#-desktop-gui) · [CLI Reference](#-cli-reference) · [CI Recipe](#-github-actions-ci-recipe)

</div>

---

## 🌍 Plain-English Guide

Every microcontroller chip (STM32, nRF52, RP2040, ESP32) controls pins, clocks, and timers by reading and writing 8/16/32/64-bit hardware registers where tiny ranges of bits control specific switches. Chip vendors describe these switches in huge **`.svd` XML files**, and embedded devs either hand-type C `#define` bit-shift constants like `(1U << 13)` from PDFs or generate header files — where a single off-by-one shift or overlapping bitmask silently breaks clocks or wipes unrelated pins without raising any compiler error.

**SVDCheck** inspects `.svd` hardware files statically in pure Python: it parses full CMSIS-SVD constructs (`<cluster>`, `<dim>` arrays, `<alternateRegister>`, `derivedFrom`), catches overlapping or out-of-bounds bitfields inside registers, evaluates chained C `#define` vendor macros safely without `eval()`, proves mathematically that C header positions, masks, and base addresses match the `.svd`, and generates clean typed register bindings for **C23**, **Rust**, and **Zig** (`packed struct(uN)`).

---

## 💡 Why SVDCheck?

| Hand-Typed Vendor C Macros | SVDCheck |
|---|---|
| Silent `(1U << 13)` vs `(3U << 12)` typos compile cleanly in C and corrupt hardware | Safely evaluates chained C `#define` macros (e.g., `(0x1UL << RCC_CR_HSION_Pos)`) via AST and proves equality with `.svd` |
| Broken vendor `.svd` files sometimes define overlapping fields or >32-bit widths | Bitmask intersection, duplicate names, reset-value width & alignment checks reject buggy `.svd` specs (`exit 1`) |
| Separate vendor generators needed for C, Rust, or Zig | Single CLI emits C23 `_Pos`/`_Msk`, Rust `u8..u64` modules, or Zig bit-exact `packed struct(u8..u64)` with keyword escaping |

---

## 🏗️ Architecture Explained

```mermaid
flowchart LR
    SVD["mcu.svd (CMSIS-SVD)"] --> PAR["svdcheck.parser<br/>Clusters, dim Arrays, alternateRegister,<br/>derivedFrom &amp; [msb:lsb] / lsb+msb"]
    PAR -->|validate| LINT["svdcheck.lint<br/>Bitmask Overlap, Width, Reset,<br/>&amp; Offset Alignment"]
    HDR["vendor_regs.h"] -->|verify-header| AST["svdcheck.lint<br/>Chained AST C Macro Evaluator<br/>BASE / ADDR / _Pos / _Msk"]
    PAR -->|codegen| GEN["svdcheck.codegen<br/>C23 · Rust · Zig packed struct(uN)"]
    PAR -->|inspect / gui| UI["CLI &amp; Tkinter Bitfield Explorer"]
```

| Module | Responsibility |
|---|---|
| `svdcheck/parser.py` | CMSIS-SVD XML parser stripping XML namespaces, expanding `<cluster>` and `<dim>`/`<dimIncrement>`/`<dimIndex>` arrays, `<alternateRegister>`, and `derivedFrom` inheritance |
| `svdcheck/lint.py` | Register alignment/duplicate/reset/bitmask linter + AST-based safe C preprocessor evaluator resolving chained `#define` symbols and verifying `_BASE`/`_ADDR`/`_Pos`/`_Msk` |
| `svdcheck/codegen.py` | Emits C23 `#define` (`UL`/`ULL`), Rust `pub mod` constants (`u8`–`u64`, `r#` keyword escaping), and Zig bit-exact `packed struct(u8..u64)` (`@""` escaping & overlap refusal) |
| `svdcheck/inspector.py` | Peripheral/register/bitfield inspector and non-throwing verification helper |
| `svdcheck/gui.py` | Windows-10-style Tkinter desktop GUI (`svdcheck gui` / `svdcheck-gui`) with interactive Bitfield Explorer |
| `svdcheck/__main__.py` | CLI entrypoint (`validate`, `verify-header`, `inspect`, `codegen`, `gui`) |

---

## ⚙️ Core Logic Explained

1. **Full CMSIS-SVD Normalization (`svdcheck.parser`)**: Strips optional XML namespaces, expands `<cluster>` hierarchies and `<dim>`/`<dimIncrement>`/`<dimIndex>` arrays (substituting `%s`), honors `<alternateRegister>` aliases at shared offsets, and resolves `derivedFrom` attributes across peripherals, registers, and fields.
2. **Chained AST C Macro Evaluation (`svdcheck.lint`)**: Strips `/* ... */` comments and `\` line continuations, removes C casts and integer suffixes, and evaluates constant trees via `ast.parse(..., mode="eval")` against a symbol table of previously defined `#define` constants — so real CMSIS macros like `#define RCC_CR_HSION_Msk (0x1UL << RCC_CR_HSION_Pos)` resolve accurately without `eval()`.
3. **Bit-Exact `packed struct(uN)` & Keyword Escaping (`svdcheck.codegen`)**: Emits Zig `packed struct(u8)` / `u16` / `u32` / `u64` matching each register's `size_bits`, inserts `_reserved_N` padding bits, refuses overlapping fields before emitting broken code, and escapes Rust/Zig reserved keywords (`r#type`, `@"type"`).

---

## 🚀 How to Use

```powershell
pip install git+https://github.com/DeadFromInside-skibidi/svdcheck

# 1. Validate a CMSIS-SVD file for overlapping or overflowed fields
svdcheck validate stm32f4.svd --json

# 2. Prove a vendor C header matches the official .svd bitfields
svdcheck verify-header stm32f4.svd stm32f4_regs.h

# 3. Inspect peripherals, registers, or a single peripheral's memory map
svdcheck inspect stm32f4.svd --peripheral RCC

# 4. Generate typed C23, Rust, or Zig bindings
svdcheck codegen stm32f4.svd --lang c -o regs.h
svdcheck codegen stm32f4.svd --lang rust -o regs.rs
svdcheck codegen stm32f4.svd --lang zig -o regs.zig
```

<details>
<summary>📋 Sample Output (<code>svdcheck inspect</code> &amp; Zig <code>codegen</code>)</summary>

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

## 🖥️ Desktop GUI

Launch the pure-stdlib Tkinter desktop tool with `svdcheck gui` or `svdcheck-gui`:

- **Validate & Verify Header**: Load an `.svd` and optional vendor `.h` header to run SVD lint or header cross-verification.
- **Bitfield Explorer**: Browse peripherals and registers interactively and inspect exact `[msb:lsb]` bit ranges, hex masks, reset values, and access modes.
- **Codegen (C23 / Rust / Zig)**: Preview generated C23, Rust, or Zig register bindings and save directly to `.h`, `.rs`, or `.zig`.

---

## 📖 CLI Reference

| Command | Options | Purpose |
|---|---|---|
| `svdcheck validate <svd>` | `--json` | Check register alignment, duplicate offsets/names, reset bounds & bitfield overlaps (exits `1` on error) |
| `svdcheck verify-header <svd> <header.h>` | `--json` | Validate SVD and cross-verify `_BASE`, `_ADDR`, `_Pos`, `_Msk` & field macros |
| `svdcheck inspect <svd_or_h>` | `--peripheral <NAME>`, `--json` | Inspect peripheral registers/bitfields or parsed C `#define` constants |
| `svdcheck codegen <svd>` | `--lang <c\|rust\|zig>`, `-o <out>`, `--json` | Generate C23, Rust, or Zig register bindings |
| `svdcheck gui` | — | Launch the Windows-10-style Tkinter desktop GUI |

---

## 🤖 GitHub Actions CI Recipe

```yaml
- name: Gate MCU firmware headers against CMSIS-SVD
  run: |
    pip install git+https://github.com/DeadFromInside-skibidi/svdcheck
    svdcheck validate hardware/mcu.svd --json
    svdcheck verify-header hardware/mcu.svd include/mcu_regs.h --json
```

---

## 🛠️ Limitations

- C header verification evaluates integer constant `#define` expressions in a single-pass header file (it does not run a full `#ifdef`/`#include` C preprocessor across multi-file SDK trees).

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
