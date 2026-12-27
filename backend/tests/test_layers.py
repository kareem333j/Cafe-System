import ast
import sys
from importlib.util import resolve_name
from pathlib import Path
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[1]
LAYERS = {
    "domain": {"domain"},
    "application": {"domain", "application"},
    "transport": {"transport", "application"},
    "infrastructure": {"infrastructure", "domain", "application", "models"},
}


class LayerTests(TestCase):
    def test_module_dependencies(self) -> None:
        for file in (ROOT / "core/src/modules").rglob("*.py"):
            parts = file.relative_to(ROOT).parts
            if len(parts) < 6 or parts[4] not in LAYERS:
                continue
            owner, layer = parts[3:5]
            for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Import):
                    imports = [item.name for item in node.names]
                elif isinstance(node, ast.ImportFrom):
                    path = resolve_name(
                        "." * node.level + (node.module or ""), ".".join(parts[:-1])
                    )
                    imports = [path + "." + item.name for item in node.names]
                else:
                    continue
                for name in imports:
                    target = name.split(".")
                    if target[0] in sys.stdlib_module_names:
                        continue
                    if name.startswith("core.src.modules."):
                        self.assertEqual(target[3], owner, str(file))
                        self.assertIn(target[4], LAYERS[layer], str(file))
                    else:
                        self.assertNotIn(
                            target[0], {"api", "worker", "core"}, str(file)
                        )
                        self.assertNotIn(layer, {"domain", "application"}, str(file))
