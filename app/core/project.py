from __future__ import annotations

import json
import os
import sqlite3
import time
import zipfile
from pathlib import Path
from typing import Iterable

APP_DIR_NAME = ".agent"
IGNORED_DIRS = {
    ".git", ".venv", "venv", "env", "__pycache__", "node_modules",
    ".idea", ".vscode", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    "dist", "build", "site-packages", "models", "checkpoints", "cache",
}
SENSITIVE_NAMES = {".env", ".env.local", ".env.production", "id_rsa", "id_ed25519", "credentials.json", "secrets.json"}
SENSITIVE_SUFFIXES = {".pem", ".key", ".p12", ".pfx", ".keystore"}
TEXT_FILENAMES = {
    ".gitignore", ".gitattributes", ".gitkeep", ".editorconfig",
    "dockerfile", "makefile", "justfile", "procfile", "license", "readme",
    "containerfile", "vagrantfile", "gemfile", "rakefile", "brewfile",
    "global.json", "nuget.config", "packages.config", "directory.build.props",
}

TEXT_EXTENSIONS = {
    ".py", ".pyw", ".js", ".jsx", ".ts", ".tsx", ".json", ".toml", ".ini",
    ".cfg", ".conf", ".yaml", ".yml", ".md", ".rst", ".txt", ".log", ".bat", ".cmd", ".ps1", ".sh",
    ".html", ".htm", ".css", ".scss", ".sql", ".xml", ".csv", ".env", ".gitignore",
    ".java", ".kt", ".swift", ".c", ".cpp", ".h", ".hpp", ".cs", ".go", ".rs",
    ".php", ".rb", ".dart", ".ino", ".gradle", ".properties", ".dockerfile",
    # XML-based desktop/app project files and build metadata are plain text too.
    ".xaml", ".axaml", ".csproj", ".vbproj", ".fsproj", ".sln", ".slnx",
    ".resx", ".props", ".targets", ".filters", ".ruleset", ".config",
    ".manifest", ".plist", ".svg", ".kts", ".spec", ".ipynb",
    ".scss", ".sass", ".less", ".vue", ".svelte", ".mdx", ".graphql", ".gql",
    ".proto", ".http", ".rest", ".tex", ".bib", ".razor", ".cshtml",
    ".vb", ".fs", ".fsx", ".tsx", ".webmanifest", ".editorconfig", ".lock",
    ".sqlproj", ".dbml", ".gradle.kts", ".csv", ".tsv", ".rst", ".mjs", ".cjs",
}


def is_supported_text_file(path: str | Path) -> bool:
    """Return True for regular source extensions and known text-only dotfiles."""
    candidate = Path(path)
    return candidate.suffix.lower() in TEXT_EXTENSIONS or candidate.name.casefold() in TEXT_FILENAMES


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text(text, encoding="utf-8")


class ProjectManager:
    def __init__(self) -> None:
        self.root: Path | None = None
        self.memory_dir: Path | None = None

    @property
    def is_open(self) -> bool:
        return self.root is not None

    def open(self, root: str | Path) -> Path:
        path = Path(root).expanduser().resolve()
        if not path.exists() or not path.is_dir():
            raise ValueError(f"Folder projektu nie istnieje: {path}")
        self.root = path
        self.memory_dir = path / APP_DIR_NAME
        self._ensure_memory()
        self._ensure_gitignore()
        self.rebuild_index()
        return path

    def create(self, root: str | Path) -> Path:
        path = Path(root).expanduser().resolve()
        path.mkdir(parents=True, exist_ok=True)
        self.root = path
        self.memory_dir = path / APP_DIR_NAME
        self._ensure_memory()
        self._ensure_gitignore()
        self.rebuild_index()
        return path

    def _ensure_memory(self) -> None:
        assert self.memory_dir is not None
        self.memory_dir.mkdir(parents=True, exist_ok=True)
        (self.memory_dir / "conversations").mkdir(exist_ok=True)
        (self.memory_dir / "tasks").mkdir(exist_ok=True)
        _write_text(
            self.memory_dir / "PROJECT.md",
            "# Opis projektu\n\nUzupełnij, do czego służy projekt, jak go uruchamiać i jakie są najważniejsze założenia.\n",
        )
        _write_text(
            self.memory_dir / "CHANGELOG.md",
            "# Historia zmian\n\nZmiany wykonywane przez Local Code Studio będą dopisywane poniżej.\n",
        )
        _write_text(
            self.memory_dir / "DECISIONS.md",
            "# Ustalenia i decyzje\n\nWażne decyzje architektoniczne, których agent nie powinien samowolnie zmieniać.\n",
        )
        _write_text(
            self.memory_dir / "TODO.md",
            "# Następne zadania\n\n- [ ] Opisz następne kroki projektu.\n",
        )
        state_path = self.memory_dir / "CURRENT_STATE.json"
        if not state_path.exists():
            state_path.write_text(json.dumps({
                "schema": 1,
                "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "last_opened": time.strftime("%Y-%m-%d %H:%M:%S"),
                "last_file": "",
                "last_task": "",
                "known_limitations": [],
                "next_steps": [],
            }, ensure_ascii=False, indent=2), encoding="utf-8")
        db = self.memory_dir / "index.sqlite"
        with sqlite3.connect(db) as con:
            con.execute("CREATE TABLE IF NOT EXISTS files (path TEXT PRIMARY KEY, mtime REAL, size INTEGER, suffix TEXT)")
            con.execute("CREATE INDEX IF NOT EXISTS idx_files_suffix ON files(suffix)")

    def _ensure_gitignore(self) -> None:
        assert self.root is not None
        path = self.root / ".gitignore"
        additions = [".venv/", "venv/", "__pycache__/", "*.py[cod]", "node_modules/", "dist/", "build/", ".agent/index.sqlite", ".agent/usage.sqlite", ".agent/usage.sqlite-wal", ".agent/usage.sqlite-shm", ".agent/conversations/", ".agent/tasks/", ".agent/backups/", "*.log", ".DS_Store"]
        existing = path.read_text(encoding="utf-8", errors="replace").splitlines() if path.exists() else []
        merged = existing[:]
        for item in additions:
            if item not in merged:
                merged.append(item)
        path.write_text("\n".join(merged).rstrip() + "\n", encoding="utf-8")

    def require_root(self) -> Path:
        if self.root is None:
            raise RuntimeError("Najpierw otwórz projekt.")
        return self.root

    def safe_path(self, relative: str) -> Path:
        root = self.require_root()
        candidate = (root / relative).resolve()
        try:
            candidate.relative_to(root)
        except ValueError as exc:
            raise ValueError("Ścieżka wychodzi poza katalog projektu.") from exc
        return candidate

    def relative(self, path: str | Path) -> str:
        return str(Path(path).resolve().relative_to(self.require_root())).replace("\\", "/")

    def update_state(self, **updates: object) -> None:
        if self.memory_dir is None:
            return
        path = self.memory_dir / "CURRENT_STATE.json"
        try:
            state = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            state = {"schema": 1}
        state.update(updates)
        state["last_opened"] = time.strftime("%Y-%m-%d %H:%M:%S")
        path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")

    def append_changelog(self, entry: str) -> None:
        if self.memory_dir is None:
            return
        path = self.memory_dir / "CHANGELOG.md"
        stamp = time.strftime("%Y-%m-%d %H:%M")
        with path.open("a", encoding="utf-8") as handle:
            handle.write(f"\n## {stamp}\n\n{entry.strip()}\n")

    def memory_context(self, max_chars: int = 6500) -> str:
        if self.memory_dir is None:
            return "Brak otwartego projektu i pamięci projektu."
        pieces: list[str] = []
        # The three workshop artifacts are prioritized together so the coding agent
        # receives product scope, technical design and implementation order.
        priority_files = (
            ("PRODUCT_BRIEF.md", 1450),
            ("TECHNICAL_BLUEPRINT.md", 1850),
            ("MVP_ROADMAP.md", 1350),
            ("PROJECT.md", 400),
            ("CURRENT_STATE.json", 350),
            ("DECISIONS.md", 350),
            ("TODO.md", 300),
            ("CHANGELOG.md", 200),
        )
        for name, limit in priority_files:
            path = self.memory_dir / name
            if path.exists():
                try:
                    content = path.read_text(encoding="utf-8", errors="replace")[:limit]
                    pieces.append(f"### {name}\n{content}")
                except OSError:
                    pass
        result = "\n\n".join(pieces)
        return result[:max_chars] or "Pamięć projektu jest jeszcze pusta."

    def brainstorm_context(self, max_chars: int = 9000) -> str:
        """Build a compact, privacy-aware snapshot for multi-agent discussion."""
        if self.root is None:
            return "Brak otwartego projektu."
        root = self.require_root()
        chunks: list[str] = ["PAMIĘĆ PROJEKTU:\n" + self.memory_context(max_chars=3600)]
        files = self.list_files(max_items=180)
        chunks.append("STRUKTURA PROJEKTU (fragment):\n" + ("\n".join(files) if files else "Brak plików."))

        preferred = [
            "README.md", "pyproject.toml", "requirements.txt", "package.json",
            "Cargo.toml", "go.mod", "CMakeLists.txt", "Dockerfile",
            "src/main.py", "app/main.py", "main.py", "src/index.ts", "src/App.tsx",
            "src/App.vue", "index.html",
        ]
        selected: list[Path] = []
        for relative in preferred:
            path = self.safe_path(relative)
            if path.is_file() and path.name.lower() not in SENSITIVE_NAMES and path.suffix.lower() not in SENSITIVE_SUFFIXES:
                selected.append(path)
        # Add a few source entry points when project manifests alone do not describe the app.
        for relative in files:
            path = self.safe_path(relative)
            if path in selected:
                continue
            if path.suffix.lower() in {".py", ".ts", ".tsx", ".js", ".jsx", ".cs", ".go", ".rs", ".java", ".kt"}:
                selected.append(path)
            if len(selected) >= 8:
                break

        remaining = max(0, max_chars - sum(len(item) for item in chunks))
        for path in selected[:8]:
            if remaining <= 500:
                break
            try:
                if path.stat().st_size > 80_000:
                    continue
                content = path.read_text(encoding="utf-8", errors="replace")
                piece = f"\n### {self.relative(path)}\n{content[:min(2200, remaining)]}"
                chunks.append(piece)
                remaining -= len(piece)
            except (OSError, UnicodeError, ValueError):
                continue
        result = "\n\n".join(chunks)
        return result[:max_chars]

    def reset_project(self, *, create_backup: bool = True, delete_source_files: bool = False) -> Path | None:
        """Reset project memory/conversations, optionally remove source files after backup.

        The project root and .agent/backups are retained. Source deletion is opt-in.
        """
        root = self.require_root()
        memory = self.memory_dir
        assert memory is not None
        backup_path = self.create_manual_backup() if create_backup else None

        if delete_source_files:
            preserve = {APP_DIR_NAME, ".venv", "venv", "env", "node_modules", ".git"}
            for child in list(root.iterdir()):
                if child.name in preserve:
                    continue
                try:
                    if child.is_symlink() or child.is_file():
                        child.unlink(missing_ok=True)
                    elif child.is_dir():
                        import shutil
                        shutil.rmtree(child)
                except OSError as exc:
                    raise RuntimeError(f"Nie udało się usunąć {child.name}: {exc}") from exc

        # Remove all agent memory, chats, task logs, indexes and project token stats.
        # Preserve existing manual backups even when this reset does not create a new one.
        for child in list(memory.iterdir()):
            if child.name == "backups":
                continue
            try:
                if child.is_symlink() or child.is_file():
                    child.unlink(missing_ok=True)
                elif child.is_dir():
                    import shutil
                    shutil.rmtree(child)
            except OSError as exc:
                raise RuntimeError(f"Nie udało się wyczyścić pamięci agenta ({child.name}): {exc}") from exc

        self._ensure_memory()
        self._ensure_gitignore()
        self.rebuild_index()
        self.update_state(reset_at=time.strftime("%Y-%m-%d %H:%M:%S"), last_task="")
        return backup_path


    def create_manual_backup(self) -> Path:
        """Create a user-triggered ZIP backup under .agent/backups/manual."""
        root = self.require_root()
        assert self.memory_dir is not None
        backup_dir = self.memory_dir / "backups" / "manual"
        backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S") + f"_{time.time_ns() % 1_000_000_000:09d}"
        destination = backup_dir / f"project_backup_{stamp}.zip"
        ignored = set(IGNORED_DIRS) | {".git", ".venv", "venv", "env", "__pycache__", "node_modules"}
        internal_backup = (self.memory_dir / "backups").resolve()
        with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
            for current, dirs, files in os.walk(root):
                current_path = Path(current)
                dirs[:] = [name for name in dirs if name not in ignored and not name.startswith(".cache")]
                # Never place the archive into itself or copy previous backups into a new backup.
                dirs[:] = [name for name in dirs if (current_path / name).resolve() != internal_backup]
                for filename in files:
                    source = current_path / filename
                    try:
                        resolved = source.resolve()
                        if internal_backup == resolved or internal_backup in resolved.parents:
                            continue
                        if source.is_symlink() or not source.is_file():
                            continue
                        relative = source.relative_to(root)
                        archive.write(source, relative.as_posix())
                    except (OSError, ValueError):
                        continue
        return destination

    def list_files(self, subpath: str = "", max_items: int = 400) -> list[str]:
        base = self.safe_path(subpath) if subpath else self.require_root()
        if not base.exists() or not base.is_dir():
            return []
        output: list[str] = []
        for current, dirs, files in os.walk(base):
            dirs[:] = [d for d in dirs if d not in IGNORED_DIRS and not d.startswith(".")]
            current_path = Path(current)
            for filename in files:
                full = current_path / filename
                try:
                    output.append(self.relative(full))
                except ValueError:
                    continue
                if len(output) >= max_items:
                    return output
        return output

    def rebuild_index(self) -> int:
        if self.root is None or self.memory_dir is None:
            return 0
        entries: list[tuple[str, float, int, str]] = []
        for rel in self.list_files(max_items=20000):
            path = self.safe_path(rel)
            try:
                stat = path.stat()
                entries.append((rel, stat.st_mtime, stat.st_size, path.suffix.lower()))
            except OSError:
                continue
        db = self.memory_dir / "index.sqlite"
        with sqlite3.connect(db) as con:
            con.execute("DELETE FROM files")
            con.executemany("INSERT OR REPLACE INTO files(path, mtime, size, suffix) VALUES (?, ?, ?, ?)", entries)
        return len(entries)

    def search_text(self, query: str, max_results: int = 30) -> list[str]:
        q = query.casefold()
        results: list[str] = []
        for rel in self.list_files(max_items=5000):
            path = self.safe_path(rel)
            if path.name.lower() in SENSITIVE_NAMES or path.suffix.lower() in SENSITIVE_SUFFIXES:
                continue
            if path.suffix.lower() not in TEXT_EXTENSIONS and path.name not in {"Dockerfile", "Makefile"}:
                continue
            try:
                if path.stat().st_size > 1_000_000:
                    continue
                text = path.read_text(encoding="utf-8", errors="replace")
                for number, line in enumerate(text.splitlines(), 1):
                    if q in line.casefold():
                        results.append(f"{rel}:{number}: {line.strip()[:240]}")
                        if len(results) >= max_results:
                            return results
            except (OSError, UnicodeError):
                continue
        return results
