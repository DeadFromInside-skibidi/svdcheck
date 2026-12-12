# Changelog

## 0.2.0

### Fixed
- **CMSIS-SVD `<cluster>`, `<dim>` arrays & `<alternateRegister>` (`svdcheck.parser`, `svdcheck.lint`)**: Stripped XML namespaces, expanded `<cluster>` nesting and `<dim>`/`<dimIncrement>`/`<dimIndex>` arrays (`%s`), inherited `size`/`resetValue`/`access` through `derivedFrom`, treated `<alternateRegister>` aliases at shared offsets as valid when the target exists, wrapped `ET.ParseError` into `SvdError` (`ValueError`), and added duplicate-name and `resetValue` width checks.
- **Chained CMSIS `#define` evaluation (`svdcheck.lint`)**: Passed the previously parsed `defines` symbol table into `safe_c_int_expr()` so real CMSIS macros like `(0x1UL << PERIPH_REG_FIELD_Pos)` and alias defines resolve instead of silently failing; added `/* ... */` multi-line comment stripping, `\` line-continuation joining, 64-bit mask comparisons, and `<PERIPH>_BASE` / `<PERIPH>_<REG>_ADDR` verification.
- **Zig/Rust/C23 width & keyword codegen (`svdcheck.codegen`)**: Emitted width-matched `packed struct(u8/u16/u32/u64)` in `emit_zig()` instead of hardcoding `u32`, refused overlapping fields before emitting broken Zig structs, added `u64` / `ULL` support for 64-bit registers, and escaped C/Rust/Zig keywords (`r#type`, `@"type"`).

### Added
- **Inspector & verification API (`svdcheck.inspector`)**: Added `inspect_target()`, `verify_target()`, and `format_register_bitfields()`.
- **CLI upgrades (`svdcheck.__main__`)**: Added `inspect [--peripheral NAME]`, `--json` output across `validate`, `verify-header`, `inspect`, and `codegen`, and clean exit-code returns from `main()`.
- **Desktop Tkinter GUI (`svdcheck.gui`)**: Added `svdcheck gui` / `svdcheck-gui` with Validate/Verify Header, interactive Bitfield Explorer, and C23/Rust/Zig Codegen tabs.

## 0.1.0

Initial public release.

### Added
- CMSIS-SVD XML parser with `derivedFrom` support (`svdcheck.parser`).
- Register alignment, duplicate offset, and bitfield overlap/overflow linter (`svdcheck.lint`).
- AST-safe C header `#define` constant evaluator cross-checking vendor `_Pos`/`_Msk` macros (`svdcheck.lint`).
- Typed C23, Rust, and Zig `packed struct(u32)` code generator (`svdcheck.codegen`).
