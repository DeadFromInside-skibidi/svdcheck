<div align="center">

# 🧠 SVDCheck

### Static CMSIS-SVD Register Map Linter, C `#define` Cross-Verifier & C23/Rust/Zig Codegen

*Catch bitfield overlaps, width overflows, and wrong shift macros like `(1U << 13)` vs `(3U << 12)` in MCU headers — and generate typed C23, Rust, or Zig register bindings*

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://python.org)
[![Dependencies: Pure Stdlib](https://img.shields.io/badge/Dependencies-Pure%20Stdlib-2ea44f)](#)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

</div>

---

## ⚡ Quick Start

```powershell
pip install -e .
svdcheck validate stm32.svd
svdcheck verify-header stm32.svd stm32_regs.h
svdcheck codegen stm32.svd --lang zig -o regs.zig
```

## 🧪 Testing

```powershell
python -m unittest discover -s tests -v
```
