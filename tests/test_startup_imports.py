import ast
from pathlib import Path


def test_main_imports_resolve():
    """Every name imported by the entry point from the package must exist."""
    import importlib

    src = Path(__file__).resolve().parents[1] / "src" / "adware_scanner" / "__main__.py"
    tree = ast.parse(src.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("adware_scanner"):
            module = importlib.import_module(node.module)
            for alias in node.names:
                if alias.name == "*":
                    continue
                assert hasattr(module, alias.name), f"{node.module}.{alias.name} is missing"
