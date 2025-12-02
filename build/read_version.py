# build/read_version.py
from __future__ import annotations
import ast
import pathlib
import sys

UI_MAIN = pathlib.Path(__file__).resolve().parents[1] / "app" / "ui_main.py"

def get_version_from_ui_main(path: pathlib.Path) -> str:
    text = path.read_text(encoding="utf-8")
    try:
        # Parse python AST and find top-level assignment to NAME "VERSION"
        tree = ast.parse(text)
        for node in tree.body:
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id == "VERSION":
                        value = node.value
                        if isinstance(value, ast.Constant) and isinstance(value.value, str):
                            return value.value.strip()
        raise RuntimeError("VERSION not found or not a string literal")
    except Exception as e:
        raise RuntimeError(f"Failed to parse {path}: {e}")

if __name__ == "__main__":
    try:
        v = get_version_from_ui_main(UI_MAIN)
        print(v, end="")
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)
