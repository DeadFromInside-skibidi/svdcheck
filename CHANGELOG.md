# Changelog

## 0.1.0

Initial public release.

### Added
- CMSIS-SVD XML parser with `derivedFrom` support (`svdcheck.parser`).
- Register alignment, duplicate offset, and bitfield overlap/overflow linter (`svdcheck.lint`).
- AST-safe C header `#define` constant evaluator cross-checking vendor `_Pos`/`_Msk` macros (`svdcheck.lint`).
- Typed C23, Rust, and Zig `packed struct(u32)` code generator (`svdcheck.codegen`).
