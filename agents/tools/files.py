"""Herramientas de archivos con control de rutas (los agentes no pueden salir de su carpeta)."""
from __future__ import annotations

from pathlib import Path


def safe_write(workdir: str | Path, rel_path: str, content: str, allowed_prefixes: tuple[str, ...]) -> str:
    root = Path(workdir).resolve()
    target = (root / rel_path).resolve()
    if root not in target.parents:
        raise PermissionError(f"Ruta fuera del proyecto: {rel_path}")
    rel = target.relative_to(root).as_posix()
    if not rel.startswith(allowed_prefixes):
        raise PermissionError(f"El agente no tiene permiso de escribir en: {rel}")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    # crea __init__.py en paquetes nuevos
    for parent in target.parents:
        if parent == root or parent.name == "tests":
            break
        init = parent / "__init__.py"
        if not init.exists():
            init.write_text("", encoding="utf-8")
    return rel


def read_tree(workdir: str | Path, prefix: str = "tienda") -> dict[str, str]:
    root = Path(workdir)
    return {
        p.relative_to(root).as_posix(): p.read_text(encoding="utf-8")
        for p in sorted((root / prefix).rglob("*.py"))
    }
