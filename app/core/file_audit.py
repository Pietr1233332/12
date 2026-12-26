from __future__ import annotations

import ast
import json
import re
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Iterable

from app.core.project import SENSITIVE_NAMES, SENSITIVE_SUFFIXES, is_supported_text_file

MAX_AUDIT_FILES = 400
MAX_FILE_BYTES = 500_000


def audit_text_file(path: Path) -> tuple[str, list[str]]:
    """Run syntax/structure checks where a stdlib parser is available.

    Returns a status and actionable diagnostics. Languages without an available parser
    are marked as inspected-but-not-compiled, never falsely reported as syntax-clean.
    """
    suffix = path.suffix.casefold()
    try:
        text = path.read_text(encoding="utf-8-sig", errors="strict")
    except UnicodeDecodeError:
        return "pominięto", ["Plik nie jest poprawnym tekstem UTF-8; nie wykonano kontroli składni."]
    except OSError as exc:
        return "błąd odczytu", [str(exc)]

    try:
        if suffix in {".py", ".pyw"}:
            ast.parse(text, filename=str(path))
            return "poprawny składniowo", []
        if suffix == ".json":
            json.loads(text)
            return "poprawny składniowo", []
        if suffix == ".toml":
            tomllib.loads(text)
            return "poprawny składniowo", []
        if suffix in {".xml", ".xaml", ".axaml", ".csproj", ".vbproj", ".fsproj", ".resx", ".props", ".targets", ".svg", ".plist", ".manifest"}:
            ET.fromstring(text)
            return "poprawny składniowo", []
        if suffix in {".yaml", ".yml"}:
            try:
                import yaml  # type: ignore
                yaml.safe_load(text)
                return "poprawny składniowo", []
            except ImportError:
                return "odczytano; parser YAML niedostępny", ["Do pełnej kontroli YAML doinstaluj PyYAML."]
        return "odczytano; bez kompilatora", ["Plik został przejrzany tekstowo, ale nie wykonano pełnej kontroli składni dla tego języka."]
    except (SyntaxError, json.JSONDecodeError, tomllib.TOMLDecodeError, ET.ParseError) as exc:
        line = getattr(exc, "lineno", None) or getattr(exc, "position", (None,))[0]
        detail = getattr(exc, "msg", None) or str(exc)
        return "błąd składni", [f"Linia {line}: {detail}" if line else str(detail)]
    except Exception as exc:
        return "błąd kontroli", [str(exc)]


def audit_project_files(root: str | Path, relative_paths: Iterable[str] | None = None) -> str:
    """Audit selected project files (or a bounded set) without changing anything."""
    base = Path(root).expanduser().resolve()
    if not base.is_dir():
        return "Katalog projektu nie istnieje."
    candidates: list[Path] = []
    if relative_paths:
        for relative in relative_paths:
            candidate = (base / relative).resolve()
            try:
                candidate.relative_to(base)
            except ValueError:
                continue
            if candidate.is_file():
                candidates.append(candidate)
    else:
        ignored = {".git", ".venv", "venv", "node_modules", "__pycache__", "dist", "build", ".agent"}
        for current, dirs, files in __import__("os").walk(base):
            dirs[:] = [name for name in dirs if name not in ignored and not name.startswith(".")]
            for filename in files:
                path = Path(current) / filename
                if is_supported_text_file(path):
                    candidates.append(path)
                if len(candidates) >= MAX_AUDIT_FILES:
                    break
            if len(candidates) >= MAX_AUDIT_FILES:
                break
    rows: list[str] = []
    diagnostics: list[str] = []
    skipped = 0
    for path in candidates[:MAX_AUDIT_FILES]:
        if path.name.casefold() in SENSITIVE_NAMES or path.suffix.casefold() in SENSITIVE_SUFFIXES:
            skipped += 1
            continue
        try:
            size = path.stat().st_size
        except OSError:
            skipped += 1
            continue
        if size > MAX_FILE_BYTES or not is_supported_text_file(path):
            skipped += 1
            continue
        try:
            rel = path.relative_to(base).as_posix()
        except ValueError:
            continue
        status, issues = audit_text_file(path)
        rows.append(f"- `{rel}` — {status}")
        diagnostics.extend(f"  - `{rel}`: {issue}" for issue in issues)
    clean = sum("poprawny składniowo" in row for row in rows)
    uncompiled = sum("bez kompilatora" in row or "parser YAML niedostępny" in row for row in rows)
    error_statuses = ("błąd składni", "błąd kontroli", "błąd odczytu")
    errors = sum(any(status in row for status in error_statuses) for row in rows)
    result = [
        "## Audyt plików projektu",
        f"Przejrzano: {len(rows)} · poprawne parserem: {clean} · błędy: {errors} · wymagają ręcznej inspekcji/kompilatora: {uncompiled} · pominięte: {skipped}.",
        "\n".join(rows) if rows else "Nie znaleziono obsługiwanych plików tekstowych.",
    ]
    if diagnostics:
        result.extend(["## Uwagi i błędy", "\n".join(diagnostics[:160])])
    result.append("Kontrola statyczna nie zastępuje kompilacji i testów uruchomieniowych.")
    return "\n\n".join(result)
