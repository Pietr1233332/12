from __future__ import annotations

import base64
from pathlib import Path

from PySide6.QtCore import QUrl, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QPushButton, QTextBrowser, QVBoxLayout, QWidget

try:
    from PySide6.QtWebEngineCore import QWebEnginePage
    from PySide6.QtWebEngineWidgets import QWebEngineView
    WEBENGINE_AVAILABLE = True
except Exception:  # Keep the application usable if WebEngine is unavailable.
    QWebEnginePage = object  # type: ignore[assignment,misc]
    QWebEngineView = None  # type: ignore[assignment,misc]
    WEBENGINE_AVAILABLE = False


if WEBENGINE_AVAILABLE:
    class ConsoleWebPage(QWebEnginePage):
        console_message = Signal(str)

        def javaScriptConsoleMessage(self, level, message: str, line_number: int, source_id: str) -> None:
            level_name = getattr(level, "name", str(level)).lower()
            self.console_message.emit(f"JS {level_name}: {message} ({source_id}:{line_number})")


class WebPreview(QWidget):
    """Embedded Chromium preview with screenshot capture and JS inspection bridge."""

    console_message = Signal(str)
    load_status = Signal(str)
    url_changed = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.current_file: Path | None = None
        self.current_url = ""
        self.live_html = ""
        self.live_base_url = QUrl()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)

        nav = QHBoxLayout()
        self.address = QLineEdit()
        self.address.setPlaceholderText("Adres podglądu: plik HTML albo http://localhost:3000")
        self.go_button = QPushButton("Otwórz")
        self.reload_button = QPushButton("↻")
        self.reload_button.setToolTip("Odśwież podgląd")
        nav.addWidget(self.address, 1)
        nav.addWidget(self.go_button)
        nav.addWidget(self.reload_button)
        layout.addLayout(nav)

        self.engine_label = QLabel()
        self.engine_label.setObjectName("mutedLabel")
        layout.addWidget(self.engine_label)

        if WEBENGINE_AVAILABLE:
            self.view = QWebEngineView(self)
            self.page = ConsoleWebPage(self.view)
            self.view.setPage(self.page)
            self.page.console_message.connect(self.console_message.emit)
            self.view.loadStarted.connect(lambda: self.load_status.emit("Ładowanie podglądu…"))
            self.view.loadFinished.connect(self._on_load_finished)
            self.view.urlChanged.connect(self._on_url_changed)
            self.engine_label.setText("Silnik: Chromium / Qt WebEngine · obsługa JavaScript")
        else:
            self.view = QTextBrowser(self)
            self.view.setOpenExternalLinks(True)
            self.engine_label.setText("Silnik: QTextBrowser (tryb awaryjny) · JavaScript i automatyzacja niedostępne. Zainstaluj PySide6-WebEngine.")
            self.view.setHtml("<h3>Podgląd projektu</h3><p>Silnik WebEngine nie jest dostępny. Zainstaluj zależność PySide6-WebEngine przez SETUP.bat.</p>")
        layout.addWidget(self.view, 1)
        self.go_button.clicked.connect(self.navigate_from_address)
        self.address.returnPressed.connect(self.navigate_from_address)
        self.reload_button.clicked.connect(self.reload)

    @property
    def supports_automation(self) -> bool:
        return WEBENGINE_AVAILABLE

    def _on_load_finished(self, ok: bool) -> None:
        status = "Podgląd załadowany." if ok else "Nie udało się załadować podglądu. Sprawdź adres i logi JavaScript."
        self.load_status.emit(status)

    def _on_url_changed(self, url: QUrl) -> None:
        self.current_url = url.toString()
        self.address.setText(self.current_url)
        self.url_changed.emit(self.current_url)

    def navigate_from_address(self) -> None:
        raw = self.address.text().strip()
        if not raw:
            return
        if raw.startswith(("http://", "https://", "file://")):
            url = QUrl(raw)
        else:
            candidate = Path(raw).expanduser()
            if candidate.exists():
                url = QUrl.fromLocalFile(str(candidate.resolve()))
            else:
                url = QUrl("http://" + raw)
        self.current_file = Path(url.toLocalFile()) if url.isLocalFile() else None
        self.live_html = ""
        self.current_url = url.toString()
        if WEBENGINE_AVAILABLE:
            self.view.setUrl(url)
        else:
            self.view.setSource(url)

    def show_file(self, path: Path) -> None:
        self.current_file = path.resolve()
        self.live_html = ""
        url = QUrl.fromLocalFile(str(self.current_file))
        self.current_url = url.toString()
        self.address.setText(self.current_url)
        if WEBENGINE_AVAILABLE:
            self.view.setUrl(url)
        else:
            self.view.setSource(url)

    def show_editor_content(self, path: Path, html: str) -> None:
        """Render the unsaved editor buffer, using the file folder for relative assets."""
        self.current_file = path.resolve()
        self.live_html = html
        self.live_base_url = QUrl.fromLocalFile(str(self.current_file.parent) + "/")
        self.current_url = QUrl.fromLocalFile(str(self.current_file)).toString()
        self.address.setText(self.current_url)
        if WEBENGINE_AVAILABLE:
            self.view.setHtml(html, self.live_base_url)
        else:
            self.view.setHtml(html)

    def show_message(self, html: str) -> None:
        self.current_file = None
        self.current_url = ""
        self.live_html = ""
        self.address.clear()
        if WEBENGINE_AVAILABLE:
            self.view.setHtml(html)
        else:
            self.view.setHtml(html)

    def reload(self) -> None:
        if self.live_html and WEBENGINE_AVAILABLE:
            self.view.setHtml(self.live_html, self.live_base_url)
        elif WEBENGINE_AVAILABLE:
            self.view.reload()
        elif self.current_file:
            self.view.setSource(QUrl.fromLocalFile(str(self.current_file)))

    def refresh_if_matches(self, path: Path) -> None:
        if self.current_file and self.current_file.resolve() == path.resolve():
            self.reload()

    def run_javascript(self, script: str, callback) -> None:
        if not WEBENGINE_AVAILABLE:
            callback({"ok": False, "error": "Qt WebEngine nie jest zainstalowany."})
            return
        self.view.page().runJavaScript(script, callback)

    def capture_png_base64(self) -> str:
        if not WEBENGINE_AVAILABLE:
            raise RuntimeError("Zrzut ekranu wymaga Qt WebEngine. Uruchom SETUP.bat, aby zainstalować PySide6-WebEngine.")
        image = self.view.grab().toImage()
        if image.isNull():
            raise RuntimeError("Podgląd nie zwrócił obrazu. Poczekaj na zakończenie ładowania i spróbuj ponownie.")
        from PySide6.QtCore import QBuffer, QIODevice
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        if not image.save(buffer, "PNG"):
            raise RuntimeError("Nie udało się zakodować zrzutu ekranu PNG.")
        return base64.b64encode(bytes(buffer.data())).decode("ascii")
