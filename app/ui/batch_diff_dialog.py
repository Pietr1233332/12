from __future__ import annotations

import difflib
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QPushButton, QPlainTextEdit, QSplitter,
    QTabWidget, QVBoxLayout, QWidget,
)
from PySide6.QtCore import Qt


class BatchDiffApprovalDialog(QDialog):
    """One approval screen for an agent-generated group of related project files."""

    def __init__(self, files: list[dict[str, str]], reason: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Przegląd pakietu zmian agenta")
        self.resize(1240, 820)
        self.setMinimumSize(900, 620)
        layout = QVBoxLayout(self)
        title = QLabel(f"<b>Agent proponuje {len(files)} plików</b>")
        layout.addWidget(title)
        why = QLabel("Powód: " + (reason or "Nie podano"))
        why.setWordWrap(True)
        why.setObjectName("mutedLabel")
        layout.addWidget(why)
        self.tabs = QTabWidget()
        for item in files:
            self.tabs.addTab(self._file_tab(item), item["path"])
        layout.addWidget(self.tabs, 1)
        buttons = QHBoxLayout()
        buttons.addWidget(QLabel("Zatwierdzenie zapisze cały pakiet. Odrzucenie nie zapisze żadnego pliku."), 1)
        reject = QPushButton("Odrzuć cały pakiet")
        reject.clicked.connect(self.reject)
        approve = QPushButton("Zatwierdź i zapisz wszystkie pliki")
        approve.setObjectName("primaryButton")
        approve.clicked.connect(self.accept)
        buttons.addWidget(reject)
        buttons.addWidget(approve)
        layout.addLayout(buttons)

    @staticmethod
    def _view(text: str) -> QPlainTextEdit:
        result = QPlainTextEdit()
        result.setReadOnly(True)
        result.setPlainText(text)
        font = QFont("Consolas", 9)
        font.setStyleHint(QFont.StyleHint.Monospace)
        result.setFont(font)
        result.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        return result

    def _file_tab(self, item: dict[str, str]) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self._view(item.get("old_content", "")))
        splitter.addWidget(self._view(item.get("new_content", "")))
        splitter.setSizes([1, 1])
        layout.addWidget(QLabel("OBECNA TREŚĆ  ←   →  PROPONOWANA TREŚĆ"))
        layout.addWidget(splitter, 2)
        diff = difflib.unified_diff(
            item.get("old_content", "").splitlines(),
            item.get("new_content", "").splitlines(),
            fromfile="a/" + item["path"], tofile="b/" + item["path"], lineterm="", n=3,
        )
        diff_view = self._view("\n".join(diff) or "Brak różnic.")
        layout.addWidget(QLabel("RÓŻNICE"))
        layout.addWidget(diff_view, 1)
        return widget
