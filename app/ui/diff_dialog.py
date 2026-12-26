from __future__ import annotations

from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QPushButton, QPlainTextEdit,
    QSplitter, QVBoxLayout,
)
from PySide6.QtCore import Qt


class DiffApprovalDialog(QDialog):
    """Review a proposed file replacement before it is written to disk."""

    def __init__(self, path: str, reason: str, old_content: str, new_content: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Przegląd zmiany · {path}")
        self.resize(1120, 760)
        self.setMinimumSize(820, 560)

        layout = QVBoxLayout(self)
        heading = QLabel(f"<b>Agent proponuje zmianę pliku:</b> {path}")
        heading.setWordWrap(True)
        layout.addWidget(heading)
        why = QLabel(f"Powód: {reason or 'Nie podano uzasadnienia'}")
        why.setWordWrap(True)
        why.setObjectName("mutedLabel")
        layout.addWidget(why)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        self.old_view = self._make_view(old_content)
        self.new_view = self._make_view(new_content)
        old_panel = self._panel("OBECNA WERSJA", self.old_view)
        new_panel = self._panel("PROPONOWANA WERSJA", self.new_view)
        splitter.addWidget(old_panel)
        splitter.addWidget(new_panel)
        splitter.setSizes([1, 1])
        layout.addWidget(splitter, 1)

        self.diff_view = self._make_view(self._make_unified_diff(path, old_content, new_content))
        self.diff_view.setMaximumHeight(170)
        diff_panel = self._panel("SKRÓT RÓŻNIC (UNIFIED DIFF)", self.diff_view)
        layout.addWidget(diff_panel)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        reject = QPushButton("Odrzuć zmianę")
        reject.clicked.connect(self.reject)
        approve = QPushButton("Zatwierdź i zapisz")
        approve.setObjectName("primaryButton")
        approve.clicked.connect(self.accept)
        buttons.addWidget(reject)
        buttons.addWidget(approve)
        layout.addLayout(buttons)

    @staticmethod
    def _make_view(text: str) -> QPlainTextEdit:
        view = QPlainTextEdit()
        view.setReadOnly(True)
        view.setPlainText(text)
        font = QFont("Consolas", 9)
        font.setStyleHint(QFont.StyleHint.Monospace)
        view.setFont(font)
        view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        return view

    @staticmethod
    def _panel(title: str, child: QPlainTextEdit):
        from PySide6.QtWidgets import QFrame
        panel = QFrame()
        panel.setObjectName("diffPanel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(6, 6, 6, 6)
        label = QLabel(title)
        label.setObjectName("sectionLabel")
        layout.addWidget(label)
        layout.addWidget(child, 1)
        return panel

    @staticmethod
    def _make_unified_diff(path: str, old_content: str, new_content: str) -> str:
        import difflib
        diff = difflib.unified_diff(
            old_content.splitlines(),
            new_content.splitlines(),
            fromfile=f"a/{path}",
            tofile=f"b/{path}",
            lineterm="",
            n=3,
        )
        return "\n".join(diff) or "Brak różnic tekstowych."
