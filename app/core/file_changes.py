from __future__ import annotations

import shutil
import time
from pathlib import Path

from app.core.project import ProjectManager


def save_text_with_backup(project: ProjectManager, relative_path: str, content: str) -> str:
    """Write a project text file without a diff popup, preserving the previous version."""
    root = project.require_root()
    target = project.safe_path(relative_path)
    if target == root or target.is_dir() or target.is_symlink():
        raise ValueError("Ścieżka nie wskazuje na bezpieczny plik.")

    backup_relative = ""
    if target.exists():
        stamp = time.strftime("%Y%m%d_%H%M%S") + f"_{time.time_ns() % 1_000_000:06d}"
        backup_root = project.memory_dir / "backups" / stamp
        backup = backup_root / relative_path
        backup.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(target, backup)
        backup_relative = str(backup.relative_to(root))

    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".lcs-tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(target)
    return backup_relative
