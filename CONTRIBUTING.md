# Contributing to SVDCheck

Thanks for helping improve **SVDCheck**! Keep `.svd` parsing, safe AST C header verification, and C/Rust/Zig code generation zero-dependency Python stdlib.

## Setup

```powershell
git clone https://github.com/DeadFromInside-skibidi/svdcheck
cd svdcheck
pip install -e .
python -m unittest discover -s tests -v
```

## Codebase Map

| Module | Role |
|---|---|
| `svdcheck/parser.py` | CMSIS-SVD XML parser (`derivedFrom` + bitfield specs) |
| `svdcheck/lint.py` | Register alignment/overlap linter & safe AST C `#define` verifier |
| `svdcheck/codegen.py` | C23, Rust, and Zig `packed struct(u32)` code generator |
| `svdcheck/__main__.py` | `svdcheck` CLI entrypoint |
