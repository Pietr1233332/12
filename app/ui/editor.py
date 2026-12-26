from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QTextCharFormat, QSyntaxHighlighter
from PySide6.QtWidgets import QPlainTextEdit, QWidget


class PythonHighlighter(QSyntaxHighlighter):
    def __init__(self, document, language: str = "python") -> None:
        super().__init__(document)
        self.rules: list[tuple[re.Pattern[str], QTextCharFormat]] = []
        self._add(r"\b(def|class|return|if|elif|else|for|while|break|continue|try|except|finally|raise|with|as|import|from|pass|yield|async|await|lambda|global|nonlocal|in|is|not|and|or|match|case)\b", "#C7A7F2")
        self._add(r"\b(True|False|None|self|this|null|undefined|true|false)\b", "#F0A27D")
        self._add(r"\b\d+(?:\.\d+)?\b", "#F0A27D")
        self._add(r"#[^\n]*|//[^\n]*", "#697386")
        self._add(r"\b[A-Z][A-Z0-9_]{2,}\b", "#FFCB6B")
        self._add(r"\b(?:print|len|range|open|str|int|float|list|dict|set|tuple|super|enumerate|zip|map|filter)\b", "#82AAFF")
        self._add(r"\b(?:function|const|let|var|new|throw|switch|export|default|extends|implements|public|private|static)\b", "#C7A7F2")
        self._add(r"\b(?:TODO|FIXME|NOTE|BUG)\b", "#FFCB6B")
        self.quote_format = QTextCharFormat()
        self.quote_format.setForeground(QColor("#C3E88D"))
        self.language = language

    def _add(self, pattern: str, color: str) -> None:
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(color))
        self.rules.append((re.compile(pattern), fmt))

    def highlightBlock(self, text: str) -> None:
        for pattern, fmt in self.rules:
            for match in pattern.finditer(text):
                self.setFormat(match.start(), match.end() - match.start(), fmt)
        # Lightweight quoted-string highlighting.
        for pattern in (r"'(?:[^'\\]|\\.)*'", r'"(?:[^"\\]|\\.)*"', r"`(?:[^`\\]|\\.)*`"):
            for match in re.finditer(pattern, text):
                self.setFormat(match.start(), match.end() - match.start(), self.quote_format)


class LineNumberArea(QWidget):
    def __init__(self, editor: "CodeEditor") -> None:
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self) -> QSize:
        return QSize(self.editor.line_number_width(), 0)

    def paintEvent(self, event) -> None:
        self.editor.paint_line_numbers(event)


class CodeEditor(QPlainTextEdit):
    def __init__(self, path: str | Path | None = None, parent=None) -> None:
        super().__init__(parent)
        self.path = Path(path) if path else None
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        font = QFont("Consolas", 10)
        font.setStyleHint(QFont.StyleHint.Monospace)
        self.setFont(font)
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance(" ") * 4)
        self.setStyleSheet("QPlainTextEdit { background:#0F1B25; color:#DCE7EC; border:0; selection-background-color:#28555B; padding:6px; }")
        self.line_area = LineNumberArea(self)
        self.blockCountChanged.connect(self.update_line_number_width)
        self.updateRequest.connect(self.update_line_number_area)
        self.cursorPositionChanged.connect(self.highlight_current_line)
        self.highlighter = PythonHighlighter(self.document(), self._language())
        self.update_line_number_width(0)
        self.highlight_current_line()

    def _language(self) -> str:
        return self.path.suffix.lower() if self.path else "python"

    def line_number_width(self) -> int:
        digits = max(2, len(str(max(1, self.blockCount()))))
        return 12 + self.fontMetrics().horizontalAdvance("9") * digits

    def update_line_number_width(self, _):
        self.setViewportMargins(self.line_number_width(), 0, 0, 0)

    def update_line_number_area(self, rect: QRect, dy: int) -> None:
        if dy:
            self.line_area.scroll(0, dy)
        else:
            self.line_area.update(0, rect.y(), self.line_area.width(), rect.height())
        if rect.contains(self.viewport().rect()):
            self.update_line_number_width(0)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        cr = self.contentsRect()
        self.line_area.setGeometry(QRect(cr.left(), cr.top(), self.line_number_width(), cr.height()))

    def paint_line_numbers(self, event) -> None:
        painter = QPainter(self.line_area)
        painter.fillRect(event.rect(), QColor("#0C151E"))
        block = self.firstVisibleBlock()
        block_number = block.blockNumber()
        top = round(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        bottom = top + round(self.blockBoundingRect(block).height())
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                color = QColor("#718792")
                if block_number == self.textCursor().blockNumber():
                    color = QColor("#75D6C9")
                painter.setPen(color)
                painter.drawText(0, top, self.line_area.width() - 6, self.fontMetrics().height(), Qt.AlignmentFlag.AlignRight, str(block_number + 1))
            block = block.next()
            top = bottom
            bottom = top + round(self.blockBoundingRect(block).height())
            block_number += 1

    def highlight_current_line(self) -> None:
        selections = []
        if not self.isReadOnly():
            from PySide6.QtWidgets import QTextEdit
            selection = QTextEdit.ExtraSelection()
            selection.format.setBackground(QColor("#1B303A"))
            selection.format.setProperty( QTextCharFormat.Property.FullWidthSelection, True)
            selection.cursor = self.textCursor()
            selection.cursor.clearSelection()
            selections.append(selection)
        self.setExtraSelections(selections)

    def load_file(self, path: str | Path) -> None:
        file_path = Path(path)
        self.setPlainText(file_path.read_text(encoding="utf-8", errors="replace"))
        self.path = file_path
        self.highlighter = PythonHighlighter(self.document(), self._language())
        self.document().setModified(False)

    def save_file(self) -> None:
        if self.path is None:
            raise ValueError("Nie przypisano ścieżki do edytora.")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(self.toPlainText(), encoding="utf-8")
        self.document().setModified(False)
