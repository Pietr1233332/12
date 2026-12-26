from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QPlainTextEdit, QSpinBox, QTabWidget,
    QVBoxLayout, QWidget, QGridLayout,
)

from app.ui.web_preview import WebPreview


class PreviewPanel(QWidget):
    run_active_requested = Signal()
    run_exe_requested = Signal()
    send_console_requested = Signal()
    run_command_requested = Signal(str)
    run_tests_requested = Signal()
    stop_requested = Signal()
    refresh_devices_requested = Signal()
    device_action_requested = Signal(str, dict)
    screenshot_requested = Signal()
    preview_control_changed = Signal(bool)
    preview_action_requested = Signal(object)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(7, 7, 7, 7)
        layout.setSpacing(6)
        title = QLabel("URUCHAMIANIE / PODGLĄD")
        title.setObjectName("panelTitle")
        layout.addWidget(title)
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        layout.addWidget(self.tabs, 1)

        preview_page = QWidget()
        preview_layout = QVBoxLayout(preview_page)
        preview_layout.setContentsMargins(4, 6, 4, 4)
        preview_layout.setSpacing(5)
        preview_tools = QHBoxLayout()
        self.screenshot_button = QPushButton("▣ Wyślij zrzut do agenta")
        self.screenshot_button.setToolTip("Wykonaj zrzut aktualnego podglądu i dołącz go jako obraz do rozmowy z głównym agentem.")
        self.screenshot_button.clicked.connect(self.screenshot_requested.emit)
        preview_tools.addWidget(self.screenshot_button)
        self.allow_control = QCheckBox("Zezwól agentowi klikać i wpisywać w podglądzie")
        self.allow_control.setToolTip("Po włączeniu agent może wykonywać kliknięcia i wpisywać tekst w elementach strony. Wyłącz, aby natychmiast odebrać mu tę możliwość.")
        self.allow_control.toggled.connect(self.preview_control_changed.emit)
        preview_tools.addWidget(self.allow_control, 1)
        preview_layout.addLayout(preview_tools)
        self.preview_status = QLabel("Otwórz plik HTML albo wpisz adres lokalnego serwera, np. http://localhost:3000.")
        self.preview_status.setObjectName("mutedLabel")
        self.preview_status.setWordWrap(True)
        preview_layout.addWidget(self.preview_status)
        self.web_preview = WebPreview()
        self.web_preview.load_status.connect(self.preview_status.setText)
        self.web_preview.console_message.connect(self._on_js_console)
        preview_layout.addWidget(self.web_preview, 1)
        self.tabs.addTab(preview_page, "Podgląd")

        run_page = QWidget()
        run_layout = QVBoxLayout(run_page)
        run_layout.setContentsMargins(4, 6, 4, 4)
        buttons = QHBoxLayout()
        self.run_button = QPushButton("▶ Uruchom plik")
        self.run_button.clicked.connect(self.run_active_requested.emit)
        self.test_button = QPushButton("✓ Uruchom testy")
        self.test_button.clicked.connect(self.run_tests_requested.emit)
        self.stop_button = QPushButton("■ Zatrzymaj")
        self.stop_button.clicked.connect(self.stop_requested.emit)
        buttons.addWidget(self.run_button)
        buttons.addWidget(self.test_button)
        buttons.addWidget(self.stop_button)
        run_layout.addLayout(buttons)
        exe_row = QHBoxLayout()
        self.run_exe_button = QPushButton("Uruchom EXE…")
        self.run_exe_button.clicked.connect(self.run_exe_requested.emit)
        exe_row.addWidget(self.run_exe_button)
        exe_row.addWidget(QLabel("Uruchom dowolny plik wykonywalny Windows w tym panelu"))
        exe_row.addStretch(1)
        run_layout.addLayout(exe_row)
        self.command = QLineEdit()
        self.command.setPlaceholderText("Polecenie w katalogu projektu (np. python app.py)")
        command_row = QHBoxLayout()
        command_row.addWidget(self.command, 1)
        self.command_button = QPushButton("Wykonaj")
        self.command_button.clicked.connect(lambda: self.run_command_requested.emit(self.command.text().strip()))
        command_row.addWidget(self.command_button)
        run_layout.addLayout(command_row)
        console_actions = QHBoxLayout()
        console_actions.addWidget(QLabel("Wyjście programu / błędy"))
        console_actions.addStretch(1)
        self.send_console_button = QPushButton("Wyślij logi do agenta")
        self.send_console_button.setToolTip("Dołącza ostatnie wyjście programu do rozmowy, aby model mógł przeanalizować błędy.")
        self.send_console_button.clicked.connect(self.send_console_requested.emit)
        console_actions.addWidget(self.send_console_button)
        run_layout.addLayout(console_actions)
        self.console = QPlainTextEdit()
        self.console.setReadOnly(True)
        self.console.setMaximumBlockCount(4000)
        self.console.setObjectName("consoleOutput")
        run_layout.addWidget(self.console, 1)
        self.tabs.addTab(run_page, "Uruchamianie")

        device_page = QWidget()
        device_layout = QVBoxLayout(device_page)
        device_layout.setContentsMargins(6, 6, 6, 6)
        device_layout.setSpacing(5)
        device_top = QHBoxLayout()
        device_top.addWidget(QLabel("URZĄDZENIA PODŁĄCZONE DO KOMPUTERA"))
        device_top.addStretch(1)
        self.refresh_devices_button = QPushButton("Skanuj ponownie")
        self.refresh_devices_button.clicked.connect(self.refresh_devices_requested.emit)
        device_top.addWidget(self.refresh_devices_button)
        device_layout.addLayout(device_top)
        self.devices_output = QPlainTextEdit()
        self.devices_output.setReadOnly(True)
        self.devices_output.setMaximumHeight(145)
        self.devices_output.setObjectName("consoleOutput")
        device_layout.addWidget(self.devices_output)

        self.device_tabs = QTabWidget()
        device_layout.addWidget(self.device_tabs, 1)

        android_page = QWidget()
        android_layout = QVBoxLayout(android_page)
        android_form = QFormLayout()
        self.android_device = QComboBox()
        self.android_device.setEditable(True)
        self.android_device.setPlaceholderText("Wybierz urządzenie ADB")
        android_form.addRow("Urządzenie", self.android_device)
        android_layout.addLayout(android_form)
        android_buttons = QHBoxLayout()
        for label, action in (("Informacje", "android_info"), ("Odczytaj logcat", "android_logcat"), ("Instaluj APK…", "android_install"), ("Wyślij plik…", "android_push")):
            button = QPushButton(label)
            button.clicked.connect(lambda _checked=False, act=action: self.device_action_requested.emit(act, {"serial": self._android_serial()}))
            android_buttons.addWidget(button)
        android_layout.addLayout(android_buttons)
        android_layout.addWidget(QLabel("Odblokuj telefon, włącz debugowanie USB i zaakceptuj klucz RSA komputera. Instalowanie APK i kopiowanie plików wymagają dodatkowego potwierdzenia."))
        self.device_tabs.addTab(android_page, "Android")

        ssh_page = QWidget()
        ssh_layout = QVBoxLayout(ssh_page)
        ssh_form = QFormLayout()
        self.ssh_host = QLineEdit()
        self.ssh_host.setPlaceholderText("np. raspberrypi.local lub adres IP")
        self.ssh_user = QLineEdit()
        self.ssh_user.setPlaceholderText("np. pi")
        self.ssh_port = QSpinBox()
        self.ssh_port.setRange(1, 65535)
        self.ssh_port.setValue(22)
        self.ssh_command = QLineEdit("uname -a && cat /etc/os-release")
        ssh_form.addRow("Host", self.ssh_host)
        ssh_form.addRow("Użytkownik", self.ssh_user)
        ssh_form.addRow("Port", self.ssh_port)
        ssh_form.addRow("Polecenie zdalne", self.ssh_command)
        ssh_layout.addLayout(ssh_form)
        ssh_buttons = QHBoxLayout()
        ssh_test = QPushButton("Testuj połączenie")
        ssh_test.clicked.connect(lambda: self.device_action_requested.emit("ssh_test", self._ssh_values()))
        ssh_run = QPushButton("Uruchom polecenie…")
        ssh_run.clicked.connect(lambda: self.device_action_requested.emit("ssh_command", self._ssh_values()))
        ssh_buttons.addWidget(ssh_test)
        ssh_buttons.addWidget(ssh_run)
        ssh_layout.addLayout(ssh_buttons)
        ssh_layout.addWidget(QLabel("Używany jest OpenSSH i skonfigurowany klucz/ssh-agent. Aplikacja nie zapisuje haseł. Polecenia zdalne wymagają potwierdzenia."))
        ssh_layout.addStretch(1)
        self.device_tabs.addTab(ssh_page, "Raspberry / SSH")

        board_page = QWidget()
        board_layout = QVBoxLayout(board_page)
        board_form = QFormLayout()
        self.board_port = QComboBox()
        self.board_port.setEditable(True)
        self.board_port.setPlaceholderText("COM3")
        self.board_fqbn = QLineEdit("arduino:avr:uno")
        self.board_sketch = QLineEdit()
        self.board_sketch.setPlaceholderText("Folder szkicu, np. firmware/MySketch")
        board_form.addRow("Port", self.board_port)
        board_form.addRow("FQBN płytki", self.board_fqbn)
        board_form.addRow("Folder szkicu", self.board_sketch)
        board_layout.addLayout(board_form)
        board_buttons = QHBoxLayout()
        board_detect = QPushButton("Wykryj płytki")
        board_detect.clicked.connect(lambda: self.device_action_requested.emit("arduino_board_list", {}))
        board_compile = QPushButton("Kompiluj")
        board_compile.clicked.connect(lambda: self.device_action_requested.emit("arduino_compile", self._board_values()))
        board_upload = QPushButton("Wgraj firmware…")
        board_upload.clicked.connect(lambda: self.device_action_requested.emit("arduino_upload", self._board_values()))
        board_buttons.addWidget(board_detect)
        board_buttons.addWidget(board_compile)
        board_buttons.addWidget(board_upload)
        board_layout.addLayout(board_buttons)
        board_layout.addWidget(QLabel("Kompilacja korzysta z Arduino CLI. Obsługa ESP32 jest możliwa po zainstalowaniu odpowiedniego core i podaniu jego FQBN. Wgrywanie zmienia firmware urządzenia i wymaga potwierdzenia."))
        board_layout.addStretch(1)
        self.device_tabs.addTab(board_page, "Arduino / ESP32")

        other_page = QWidget()
        other_layout = QVBoxLayout(other_page)
        other_layout.setContentsMargins(6, 6, 6, 6)
        other_layout.addWidget(QLabel("Dodatkowe platformy i urządzenia wykrywane przez system"))
        other_layout.addWidget(QLabel(
            "iPhone/iPad (libimobiledevice), Android bootloader (Fastboot), Windows USB/Plug and Play, "
            "Docker, WSL oraz urządzenia dostępne przez OpenSSH. Dostępność zależy od narzędzi zainstalowanych w PATH."
        ))
        other_buttons = QGridLayout()
        other_buttons.setHorizontalSpacing(5)
        other_buttons.setVerticalSpacing(5)
        for index, (label, action) in enumerate((
            ("iPhone / iPad", "ios_list"), ("Android Fastboot", "fastboot_list"),
            ("Windows USB", "usb_list"), ("Bluetooth", "bluetooth_list"),
            ("Docker", "docker_ps"), ("WSL", "wsl_list"), ("Kubernetes", "kubectl_nodes"),
        )):
            button = QPushButton(label)
            button.clicked.connect(lambda _checked=False, act=action: self.device_action_requested.emit(act, {}))
            other_buttons.addWidget(button, index // 2, index % 2)
        other_layout.addLayout(other_buttons)
        other_layout.addStretch(1)
        self.device_tabs.addTab(other_page, "Inne / USB / WSL")
        self.tabs.addTab(device_page, "Urządzenia")

        logs_page = QWidget()
        logs_layout = QVBoxLayout(logs_page)
        logs_layout.setContentsMargins(4, 6, 4, 4)
        log_buttons = QHBoxLayout()
        log_buttons.addWidget(QLabel("Dziennik aplikacji, agenta i błędów JavaScript"))
        log_buttons.addStretch(1)
        self.clear_logs_button = QPushButton("Wyczyść widok")
        self.clear_logs_button.clicked.connect(lambda: self.log_output.clear())
        log_buttons.addWidget(self.clear_logs_button)
        logs_layout.addLayout(log_buttons)
        self.log_output = QPlainTextEdit()
        self.log_output.setReadOnly(True)
        self.log_output.setMaximumBlockCount(2500)
        self.log_output.setObjectName("logOutput")
        logs_layout.addWidget(self.log_output, 1)
        self.tabs.addTab(logs_page, "Logi")

    @property
    def preview_supports_automation(self) -> bool:
        return self.web_preview.supports_automation

    def show_file(self, path: Path) -> None:
        if path.suffix.lower() in {".html", ".htm"}:
            self.web_preview.show_file(path)
            self.tabs.setCurrentIndex(0)
        else:
            safe_name = path.name.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            self.web_preview.show_message(
                "<div style='font-family:Segoe UI;color:#aab8c5;padding:18px'>"
                f"<h3>Podgląd projektu</h3><p>Aktywny plik: {safe_name}</p>"
                "<p>Dla aplikacji webowych otwórz plik HTML albo wpisz adres lokalnego serwera, np. http://localhost:3000.</p>"
                "<p>Programy desktopowe będą uruchamiane w osobnym oknie Windows.</p></div>"
            )

    def show_editor_content(self, path: Path, content: str) -> None:
        if path.suffix.lower() in {".html", ".htm"}:
            self.web_preview.show_editor_content(path, content)
            self.tabs.setCurrentIndex(0)

    def refresh_if_matches(self, path: Path) -> None:
        self.web_preview.refresh_if_matches(path)

    def run_javascript(self, script: str, callback) -> None:
        self.web_preview.run_javascript(script, callback)

    def capture_screenshot(self) -> str:
        return self.web_preview.capture_png_base64()

    def append_console(self, text: str) -> None:
        self.console.appendPlainText(text)
        self.tabs.setCurrentIndex(1)

    def append_log(self, text: str) -> None:
        self.log_output.appendPlainText(text)

    def _android_serial(self) -> str:
        value = self.android_device.currentData()
        if value:
            return str(value)
        return self.android_device.currentText().split(" · ", 1)[0].strip()

    def _ssh_values(self) -> dict:
        return {
            "host": self.ssh_host.text().strip(),
            "user": self.ssh_user.text().strip(),
            "port": self.ssh_port.value(),
            "command": self.ssh_command.text().strip(),
        }

    def _board_values(self) -> dict:
        return {
            "port": self.board_port.currentText().strip(),
            "fqbn": self.board_fqbn.text().strip(),
            "sketch": self.board_sketch.text().strip(),
        }

    def set_devices(self, text: str) -> None:
        self.devices_output.setPlainText(text)

    def set_device_inventory(self, inventory: dict) -> None:
        self.devices_output.setPlainText(str(inventory.get("text", "")))
        self.android_device.clear()
        for item in inventory.get("android", []):
            label = f"{item.get('serial', '')} · {item.get('state', '')}"
            self.android_device.addItem(label, item.get("serial", ""))
        if self.android_device.count():
            self.android_device.setCurrentIndex(0)
        self.board_port.clear()
        for item in inventory.get("serial", []):
            self.board_port.addItem(f"{item.get('device', '')} · {item.get('description', '')}", item.get("device", ""))
        if self.board_port.count():
            self.board_port.setCurrentIndex(0)

    def _on_js_console(self, message: str) -> None:
        self.append_log(message)
        lowered = message.lower()
        if "error" in lowered or "exception" in lowered:
            self.append_console(message)
