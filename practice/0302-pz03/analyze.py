"""AST check for the numeric precondition of DeadbandFilter."""

import ast
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[2]
TARGET = Path("src/core/deadband.py")
RULE = "DB001"
GUARD = ast.dump(ast.parse("threshold < 0 or not isfinite(threshold)", mode="eval").body)


def main():
    tree = ast.parse((ROOT / TARGET).read_text(encoding="utf-8"))
    filter_class = next(node for node in tree.body
                        if isinstance(node, ast.ClassDef) and node.name == "DeadbandFilter")
    constructor = next(node for node in filter_class.body
                       if isinstance(node, ast.FunctionDef) and node.name == "__init__")
    guard = constructor.body[0]
    bound_isfinite = any(
        isinstance(node, ast.ImportFrom) and node.level == 0 and node.module == "math"
        and any(alias.name == "isfinite" and alias.asname is None for alias in node.names)
        for node in tree.body
    )
    if (
        isinstance(guard, ast.If)
        and ast.dump(guard.test) == GUARD
        and len(guard.body) == 1
        and isinstance(guard.body[0], ast.Raise)
        and bound_isfinite
    ):
        print(f"{TARGET}: 0 findings ({RULE})")
        return 0
    print(f"{TARGET.as_posix()}:{constructor.lineno}: {RULE} "
          "expected finite and nonnegative threshold guard before storing filter state")
    return 1


if __name__ == "__main__":
    if sys.argv[1:] == ["--version"]:
        print("deadband-ast 1.0")
    else:
        sys.exit(main())
