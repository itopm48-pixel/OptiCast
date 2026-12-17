"""Generador automático de documentación de referencia para módulos Python y endpoints Flask de OptiCast.

Extrae mediante `ast` los docstrings, constantes públicas, funciones y rutas HTTP
de los módulos del proyecto y genera archivos Markdown con frontmatter válido
para Astro Starlight en `docs/src/content/docs/reference/`.
"""
from __future__ import annotations

import ast
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REFERENCE_DIR = ROOT / "docs" / "src" / "content" / "docs" / "reference"
SKIP_DIRS = {"docs", "venv", ".venv", "__pycache__", "tests", "instance", "assets", "deploy", "entregables", "static", "scripts"}


def iter_python_modules() -> list[Path]:
    modules: list[Path] = []
    for path in sorted(ROOT.glob("*.py")):
        modules.append(path)
    for subdir in sorted(ROOT.iterdir()):
        if not subdir.is_dir() or subdir.name.startswith(".") or subdir.name in SKIP_DIRS:
            continue
        for path in sorted(subdir.rglob("*.py")):
            if any(part in SKIP_DIRS for part in path.parts):
                continue
            modules.append(path)
    return modules


def format_arg(arg: ast.arg, default: ast.expr | None = None) -> str:
    text = arg.arg
    if arg.annotation is not None:
        text += f": {ast.unparse(arg.annotation)}"
    if default is not None:
        text += f" = {ast.unparse(default)}"
    return text


def format_signature(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    args = node.args
    parts: list[str] = []
    total_pos = len(args.posonlyargs) + len(args.args)
    defaults = [None] * (total_pos - len(args.defaults)) + list(args.defaults)
    pos_args = list(args.posonlyargs) + list(args.args)
    for idx, arg in enumerate(pos_args):
        parts.append(format_arg(arg, defaults[idx]))
        if args.posonlyargs and idx == len(args.posonlyargs) - 1:
            parts.append("/")
    if args.vararg:
        parts.append(f"*{format_arg(args.vararg)}")
    elif args.kwonlyargs:
        parts.append("*")
    for arg, default in zip(args.kwonlyargs, args.kw_defaults):
        parts.append(format_arg(arg, default))
    if args.kwarg:
        parts.append(f"**{format_arg(args.kwarg)}")
    ret = f" -> {ast.unparse(node.returns)}" if node.returns is not None else ""
    prefix = "async def " if isinstance(node, ast.AsyncFunctionDef) else "def "
    return f"{prefix}{node.name}({', '.join(parts)}){ret}"


def extract_route_info(decorator: ast.expr) -> tuple[str, str] | None:
    if not isinstance(decorator, ast.Call) or not isinstance(decorator.func, ast.Attribute):
        return None
    method_map = {
        "route": "GET",
        "get": "GET",
        "post": "POST",
        "put": "PUT",
        "delete": "DELETE",
        "patch": "PATCH",
    }
    attr = decorator.func.attr
    if attr not in method_map or not decorator.args:
        return None
    path_node = decorator.args[0]
    if not isinstance(path_node, ast.Constant) or not isinstance(path_node.value, str):
        return None
    methods = method_map[attr]
    for kw in decorator.keywords:
        if kw.arg == "methods" and isinstance(kw.value, (ast.List, ast.Tuple)):
            vals = [elt.value for elt in kw.value.elts if isinstance(elt, ast.Constant) and isinstance(elt.value, str)]
            if vals:
                methods = ", ".join(vals)
    return methods, path_node.value


def yaml_escape(text: str) -> str:
    return text.replace('"', '\\"').replace("\n", " ").strip()


def generate() -> None:
    if REFERENCE_DIR.exists():
        shutil.rmtree(REFERENCE_DIR)
    REFERENCE_DIR.mkdir(parents=True, exist_ok=True)

    all_routes: list[dict[str, str]] = []
    generated_count = 0

    for module_path in iter_python_modules():
        source = module_path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(module_path))
        mod_doc = ast.get_docstring(tree) or f"Referencia del módulo `{module_path.relative_to(ROOT).as_posix()}`."

        constants: list[tuple[str, str]] = []
        functions: list[dict[str, object]] = []
        classes: list[dict[str, object]] = []

        for node in tree.body:
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id.isupper() and not target.id.startswith("_"):
                        val = ast.unparse(node.value)
                        if len(val) > 120:
                            val = val[:117] + "..."
                        constants.append((target.id, val))
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.name.startswith("_"):
                    continue
                routes = [info for dec in node.decorator_list if (info := extract_route_info(dec)) is not None]
                decorators = [f"@{ast.unparse(dec)}" for dec in node.decorator_list]
                doc = ast.get_docstring(node) or ""
                for methods, route_path in routes:
                    all_routes.append({
                        "methods": methods,
                        "path": route_path,
                        "handler": f"{module_path.stem}.{node.name}",
                        "auth": "API Key (`X-API-Key`)" if any("require_api_key" in d for d in decorators)
                        else ("Sesión + CSRF" if any("protected" in d for d in decorators) else "Público (red local)"),
                        "doc": doc.splitlines()[0] if doc else "",
                    })
                functions.append({
                    "name": node.name,
                    "sig": format_signature(node),
                    "decorators": decorators,
                    "doc": doc,
                    "line": node.lineno,
                })
            elif isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
                classes.append({
                    "name": node.name,
                    "doc": ast.get_docstring(node) or "",
                    "line": node.lineno,
                })

        if not constants and not functions and not classes:
            continue

        rel_name = module_path.relative_to(ROOT).as_posix()
        first_line = mod_doc.splitlines()[0].strip()
        lines = [
            "---",
            f'title: "{yaml_escape(rel_name)}"',
            f'description: "{yaml_escape(first_line)}"',
            "---",
            "",
            mod_doc,
            "",
        ]

        if constants:
            lines.extend(["## Constantes", "", "| Nombre | Valor |", "| --- | --- |"])
            for name, val in constants:
                safe_val = val.replace("|", "\\|")
                lines.append(f"| `{name}` | `{safe_val}` |")
            lines.append("")

        if classes:
            lines.extend(["## Clases", ""])
            for cls in classes:
                lines.append(f"### `{cls['name']}` (L{cls['line']})")
                if cls["doc"]:
                    lines.extend(["", str(cls["doc"])])
                lines.append("")

        if functions:
            lines.extend(["## Funciones y rutas", ""])
            for fn in functions:
                lines.append(f"### `{fn['name']}`")
                lines.append("")
                lines.append("```python")
                for dec in fn["decorators"]:  # type: ignore[attr-defined]
                    lines.append(dec)
                lines.append(str(fn["sig"]))
                lines.append("```")
                if fn["doc"]:
                    lines.extend(["", str(fn["doc"])])
                lines.extend(["", f"*Definida en `{rel_name}` línea {fn['line']}.*", ""])

        out_file = REFERENCE_DIR / f"{module_path.stem}.md"
        out_file.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
        generated_count += 1

    if all_routes:
        api_lines = [
            "---",
            'title: "Endpoints HTTP y API"',
            'description: "Rutas web, de reproducción en TVs y API externa automática de OptiCast."',
            "---",
            "",
            "Listado generado automáticamente a partir de los decoradores de rutas en Flask (`app.py` y `management.py`).",
            "",
            "| Método | Ruta | Controlador | Autenticación |",
            "| --- | --- | --- | --- |",
        ]
        for r in all_routes:
            api_lines.append(f"| `{r['methods']}` | `{r['path']}` | `{r['handler']}` | {r['auth']} |")
        api_lines.append("")
        (REFERENCE_DIR / "api.md").write_text("\n".join(api_lines), encoding="utf-8")
        generated_count += 1

    print(f"Generados {generated_count} archivos de referencia en {REFERENCE_DIR}")


if __name__ == "__main__":
    generate()
