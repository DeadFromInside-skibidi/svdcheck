# Contributing to SVDCheck

Thanks for helping improve **SVDCheck**! Keep `.svd` parsing, safe AST C header verification, and C/Rust/Zig code generation zero-dependency Python stdlib.

## Setup

```powershell
git clone https://github.com/DeadFromInside-skibidi/svdcheck
cd svdcheck
python -m venv .venv
.venv\Scripts\activate
pip install -e .
python -m unittest discover -s tests -v
```

## Codebase Map

| Module | Role |
|---|---|
| `svdcheck/parser.py` | CMSIS-SVD XML parser (`<cluster>`, `<dim>`, `<alternateRegister>`, `derivedFrom`) |
| `svdcheck/lint.py` | Register alignment/overlap/reset linter & safe AST C `#define` verifier |
| `svdcheck/codegen.py` | C23, Rust, and Zig `packed struct(u8..u64)` code generator |
| `svdcheck/inspector.py` | SVD/header inspection & non-throwing verification helper |
| `svdcheck/gui.py` | Windows-10-style Tkinter desktop GUI & Bitfield Explorer |
| `svdcheck/__main__.py` | `svdcheck` CLI entrypoint (`validate`, `verify-header`, `inspect`, `codegen`, `gui`) |

## Guidelines

- **Pure stdlib runtime:** Zero third-party dependencies.
- **Thread-safe GUI:** Snapshot Tk variables on the main thread before spawning workers, and return results through a `queue.Queue` drained by `root.after()`.
- **Line endings:** Keep `.py`, `.toml`, `.yml`, `.md` files with LF (`\n`) per `.gitattributes`.
