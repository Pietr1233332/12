from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from PySide6.QtCore import QDir, QObject, QThread, QTimer, Signal, Qt
from PySide6.QtGui import QAction, QFont
from PySide6.QtWidgets import (
    QDialog, QFileDialog, QFileSystemModel, QHBoxLayout,
    QCheckBox, QInputDialog, QLabel, QLineEdit, QMainWindow, QMessageBox, QPushButton, QSplitter,
    QTabWidget, QTreeView, QVBoxLayout, QWidget,
)

from app.agent.agent_worker import AgentWorker, ApprovalRequest, PreviewActionRequest
from app.agent.brainstorm_worker import BrainstormWorker
from app.agent.auditor_worker import AuditorWorker
from app.agent.ollama_client import OllamaClient
from app.core.project import ProjectManager
from app.core.attachments import load_attachment_preview, MAX_ATTACHMENT_BYTES, IMAGE_EXTENSIONS, encode_image_for_vision
from app.core.agent_prompt import should_nudge_to_implement, should_allow_run
from app.core.task_continuation import build_code_continuation_prompt, archive_active_task
from app.core.resources import get_snapshot, unload_ollama_models
from app.core.token_usage import TokenUsageStore
from app.core.brainstorm import validate_workshop_document
from app.core.runner import ProcessRunner
from app.core.preview_actions import build_click_script, build_inspect_script, build_type_script
from app.devices.device_manager import (
    detect_devices, get_device_inventory, device_inventory_ids, adb_command, ssh_command,
    arduino_compile_command, arduino_upload_command,
)
from app.ui.chat_panel import ChatPanel
from app.ui.editor import CodeEditor
from app.ui.preview_panel import PreviewPanel
from app.ui.settings_dialog import SettingsDialog

APP_ROOT = Path(__file__).resolve().parents[2]
SETTINGS_PATH = APP_ROOT / "data" / "settings.json"

DEFAULT_SETTINGS = {
    "ollama_url": "http://127.0.0.1:11434",
    "main_model": "qwen3.5:9b",
    "helper_model": "qwen3.5:4b",
    "auditor_model": "qwen3.5:9b",
    "num_ctx": 8192,
    "keep_alive": "5m",
    "brainstorm_rounds": 1,
    "geometry": None,
    "main_splitter_sizes": [520, 560, 470],
    "left_splitter_sizes": [235, 590],
}


class CommandWorker(QThread):
    output = Signal(str)
    completed = Signal(int, str)
    failed = Signal(str)

    def __init__(self, runner: ProcessRunner, command: str | list[str], cwd: Path, shell: bool = False) -> None:
        super().__init__()
        self.runner = runner
        self.command = command
        self.cwd = cwd
        self.shell = shell

    def run(self) -> None:
        try:
            if self.shell:
                code = self.runner.run_command_text(str(self.command), self.cwd, self.output.emit, timeout=None)
            else:
                code = self.runner.run_command(self.command, self.cwd, self.output.emit, timeout=None)
            self.completed.emit(code, str(self.command))
        except Exception as exc:
            self.failed.emit(str(exc))


class ResourceWorker(QThread):
    finished_result = Signal(int, list)

    def __init__(self, base_url: str) -> None:
        super().__init__()
        self.base_url = base_url

    def run(self) -> None:
        count, names = unload_ollama_models(self.base_url)
        self.finished_result.emit(count, names)


class DeviceScanWorker(QThread):
    inventory_ready = Signal(dict)
    failed = Signal(str)

    def run(self) -> None:
        try:
            self.inventory_ready.emit(get_device_inventory())
        except Exception as exc:
            self.failed.emit(str(exc))


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Local Code Studio 0.12.0")
        self.resize(1600, 960)
        self.setMinimumSize(1160, 700)
        self.settings = self._load_settings()
        self.project = ProjectManager()
        self.token_usage = TokenUsageStore(APP_ROOT / "data" / "usage.sqlite")
        self.runner = ProcessRunner()
        self.client = OllamaClient(self.settings["ollama_url"])
        self.agent_worker: AgentWorker | None = None
        self.brainstorm_worker: BrainstormWorker | None = None
        self.auditor_worker: AuditorWorker | None = None
        self._current_activity_id = ""
        self._brainstorm_turns: list[dict[str, str]] = []
        self.command_worker: CommandWorker | None = None
        self.resource_worker: ResourceWorker | None = None
        self.device_scan_worker: DeviceScanWorker | None = None
        self._known_device_ids: set[str] | None = None
        self.chat_history: list[dict[str, str]] = []
        self.helper_history: list[dict[str, str]] = []
        self.brainstorm_history: list[dict[str, str]] = []
        self.auditor_history: list[dict[str, str]] = []
        self._brainstorm_destination = "brainstorm"
        self.editor_by_path: dict[str, CodeEditor] = {}
        self._create_ui()
        self._connect_ui()
        self.chat.set_brainstorm_models(
            [], self.settings["main_model"], self.settings["helper_model"],
            self.settings.get("brainstorm_models"), self.settings.get("brainstorm_moderator_model"),
        )
        self.chat.set_brainstorm_rounds(int(self.settings.get("brainstorm_rounds", 1)))
        self.preview_live_timer = QTimer(self)
        self.preview_live_timer.setSingleShot(True)
        self.preview_live_timer.setInterval(450)
        self.preview_live_timer.timeout.connect(self._update_live_preview)
        self._apply_theme()
        self._restore_layout()
        self.resource_timer = QTimer(self)
        self.resource_timer.timeout.connect(self._update_resources)
        self.resource_timer.start(2500)
        self.device_scan_timer = QTimer(self)
        self.device_scan_timer.setInterval(15000)
        self.device_scan_timer.timeout.connect(self.refresh_devices)
        self.device_scan_timer.start()
        self._update_resources()
        self._update_token_label()
        self.log("Local Code Studio 0.12.0 uruchomione. Warsztat produktu jest opcjonalny; rozmowa, kodowanie i uruchamianie pozostają rozdzielone.")
        self.refresh_models()
        QTimer.singleShot(1200, self.refresh_devices)

    def _load_settings(self) -> dict:
        try:
            data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
            data.pop("think", None)  # Thinking is now detected separately for each model.
            return {**DEFAULT_SETTINGS, **data}
        except Exception:
            return DEFAULT_SETTINGS.copy()

    def _save_settings(self) -> None:
        SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
        SETTINGS_PATH.write_text(json.dumps(self.settings, ensure_ascii=False, indent=2), encoding="utf-8")

    def _create_ui(self) -> None:
        central = QWidget()
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(8, 6, 8, 7)
        root_layout.setSpacing(5)
        self.setCentralWidget(central)

        # Compact top header: project actions stay visible but use less vertical space.
        header = QHBoxLayout()
        header.setSpacing(5)
        brand = QLabel("LOCAL CODE STUDIO")
        brand.setObjectName("brandLabel")
        header.addWidget(brand)
        header.addSpacing(8)
        self.new_project_button = QPushButton("＋ Projekt")
        self.open_project_button = QPushButton("Otwórz")
        self.save_button = QPushButton("Zapisz")
        self.checkpoint_button = QPushButton("Punkt Git")
        self.backup_button = QPushButton("Backup projektu")
        self.settings_button = QPushButton("⚙ Agent / modele")
        self.release_button = QPushButton("Zwolnij RAM / VRAM")
        for button in (self.new_project_button, self.open_project_button, self.save_button, self.checkpoint_button, self.settings_button, self.release_button):
            button.setProperty("compact", True)
            header.addWidget(button)
        header.addStretch(1)
        self.resource_label = QLabel("RAM: — · GPU: —")
        self.resource_label.setObjectName("resourceLabel")
        self.resource_label.setToolTip("Bieżące wykorzystanie pamięci RAM i VRAM")
        header.addWidget(self.resource_label)
        self.token_label = QLabel("TOK: studio 0 · projekt 0")
        self.token_label.setObjectName("resourceLabel")
        self.token_label.setToolTip("Łączna liczba tokenów wejściowych i wyjściowych zużytych przez Ollama. Globalnie oraz w bieżącym projekcie.")
        header.addWidget(self.token_label)
        root_layout.addLayout(header)

        project_row = QHBoxLayout()
        project_row.setSpacing(6)
        project_caption = QLabel("PROJEKT")
        project_caption.setObjectName("mutedLabel")
        project_row.addWidget(project_caption)
        self.project_label = QLabel("Brak otwartego projektu")
        self.project_label.setObjectName("projectPathLabel")
        self.project_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        project_row.addWidget(self.project_label, 1)
        self.backup_button.setProperty("compact", True)
        self.backup_button.setToolTip("Zapisz ręczną kopię całego projektu do .agent/backups/manual")
        project_row.addWidget(self.backup_button)
        self.layout_reset_button = QPushButton("Przywróć układ")
        self.layout_reset_button.setProperty("compact", True)
        self.layout_reset_button.setToolTip("Przywróć domyślne szerokości trzech paneli")
        project_row.addWidget(self.layout_reset_button)
        root_layout.addLayout(project_row)

        self.main_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.main_splitter.setObjectName("mainSplitter")
        self.main_splitter.setChildrenCollapsible(False)
        self.main_splitter.setHandleWidth(10)
        self.main_splitter.setOpaqueResize(True)
        root_layout.addWidget(self.main_splitter, 1)

        # LEFT: project tree + code editor tabs.
        left_panel = QWidget()
        left_panel.setObjectName("workspacePanel")
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(5, 6, 5, 6)
        left_layout.setSpacing(5)
        left_header = QHBoxLayout()
        left_header.addWidget(QLabel("PLIKI / EDYTOR"))
        left_header.addStretch(1)
        self.new_file_button = QPushButton("Nowy plik")
        self.refresh_tree_button = QPushButton("Odśwież")
        self.new_file_button.setProperty("compact", True)
        self.refresh_tree_button.setProperty("compact", True)
        left_header.addWidget(self.new_file_button)
        left_header.addWidget(self.refresh_tree_button)
        left_layout.addLayout(left_header)
        self.left_splitter = QSplitter(Qt.Orientation.Vertical)
        self.left_splitter.setChildrenCollapsible(False)
        self.left_splitter.setHandleWidth(6)
        self.file_model = QFileSystemModel(self)
        self.file_model.setFilter(QDir.Filter.AllDirs | QDir.Filter.Files | QDir.Filter.NoDotAndDotDot)
        self.file_model.setNameFilters([
            "*.py", "*.pyw", "*.js", "*.jsx", "*.ts", "*.tsx", "*.vue", "*.svelte", "*.json", "*.jsonc",
            "*.md", "*.mdx", "*.txt", "*.rst", "*.html", "*.htm", "*.css", "*.scss", "*.sass", "*.less",
            "*.toml", "*.yaml", "*.yml", "*.ini", "*.cfg", "*.conf", "*.xml", "*.xaml", "*.axaml",
            "*.csproj", "*.sln", "*.slnx", "*.props", "*.targets", "*.resx", "*.razor", "*.cshtml",
            "*.bat", "*.cmd", "*.ps1", "*.sh", "*.sql", "*.csv", "*.tsv", "*.http", "*.graphql", "*.proto",
            "*.java", "*.kt", "*.kts", "*.c", "*.cpp", "*.h", "*.hpp", "*.cs", "*.vb", "*.fs", "*.go",
            "*.rs", "*.php", "*.rb", "*.dart", "*.ino", "*.gradle", "*.ipynb", "*.svg", "*.plist",
            "Dockerfile", "Makefile", "*.gitignore", ".gitignore", ".gitattributes", ".editorconfig",
        ])
        self.file_model.setNameFilterDisables(False)
        self.file_tree = QTreeView()
        self.file_tree.setModel(self.file_model)
        self.file_tree.setHeaderHidden(True)
        for column in range(1, 4):
            self.file_tree.hideColumn(column)
        self.left_splitter.addWidget(self.file_tree)
        self.editor_tabs = QTabWidget()
        self.editor_tabs.setTabsClosable(True)
        self.editor_tabs.setMovable(True)
        self.editor_tabs.tabCloseRequested.connect(self.close_editor_tab)
        placeholder = QLabel("Otwórz plik z drzewa projektu lub utwórz nowy.")
        placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        placeholder.setObjectName("emptyStateLabel")
        self.editor_tabs.addTab(placeholder, "Start")
        self.left_splitter.addWidget(self.editor_tabs)
        sizes = self.settings.get("left_splitter_sizes", [235, 590])
        self.left_splitter.setSizes([int(x) for x in sizes])
        left_layout.addWidget(self.left_splitter, 1)
        left_panel.setMinimumWidth(255)
        self.main_splitter.addWidget(left_panel)

        # MIDDLE: chat.
        self.chat = ChatPanel()
        self.chat.setMinimumWidth(350)
        self.main_splitter.addWidget(self.chat)

        # RIGHT: preview, run, logs and connected devices.
        self.preview = PreviewPanel()
        self.preview.setMinimumWidth(275)
        self.main_splitter.addWidget(self.preview)
        sizes = self.settings.get("main_splitter_sizes", [520, 560, 470])
        self.main_splitter.setSizes([int(x) for x in sizes])
        self.main_splitter.setStretchFactor(0, 5)
        self.main_splitter.setStretchFactor(1, 5)
        self.main_splitter.setStretchFactor(2, 4)
        self.log_output = self.preview.log_output
        self.main_splitter.splitterMoved.connect(self._capture_layout)
        self.left_splitter.splitterMoved.connect(self._capture_layout)

        # Native application menus and keyboard shortcuts.
        project_menu = self.menuBar().addMenu("Projekt")
        new_action = QAction("Nowy projekt…", self)
        new_action.setShortcut("Ctrl+Shift+N")
        new_action.triggered.connect(self.create_project)
        open_action = QAction("Otwórz projekt…", self)
        open_action.setShortcut("Ctrl+O")
        open_action.triggered.connect(self.open_project)
        save_action = QAction("Zapisz projekt", self)
        save_action.setShortcut("Ctrl+S")
        save_action.triggered.connect(self.save_project)
        project_menu.addAction(new_action)
        project_menu.addAction(open_action)
        project_menu.addSeparator()
        project_menu.addAction(save_action)
        project_menu.addSeparator()
        reset_project_action = QAction("Wyczyść projekt i zacznij od nowa…", self)
        reset_project_action.setToolTip("Czyści rozmowy, pamięć agenta, zadania i indeks. Usunięcie kodu jest osobną, opcjonalną decyzją.")
        reset_project_action.triggered.connect(self.reset_project_data)
        project_menu.addAction(reset_project_action)
        view_menu = self.menuBar().addMenu("Widok")
        reset_action = QAction("Przywróć domyślne proporcje paneli", self)
        reset_action.triggered.connect(self.reset_layout)
        view_menu.addAction(reset_action)
        log_action = QAction("Otwórz zakładkę logów", self)
        log_action.triggered.connect(lambda: self.preview.tabs.setCurrentIndex(3))
        view_menu.addAction(log_action)

        status = self.statusBar()
        self.status_label = QLabel("Gotowy")
        status.addWidget(self.status_label, 1)
        self.model_status = QLabel(f"Model: {self.settings['main_model']}")
        status.addPermanentWidget(self.model_status)

    def _restore_layout(self) -> None:
        sizes = self.settings.get("main_splitter_sizes", [520, 560, 470])
        if len(sizes) == 3 and sum(int(x) for x in sizes) > 0:
            self.main_splitter.setSizes([int(x) for x in sizes])
        left_sizes = self.settings.get("left_splitter_sizes", [235, 590])
        if len(left_sizes) == 2 and sum(int(x) for x in left_sizes) > 0:
            self.left_splitter.setSizes([int(x) for x in left_sizes])

    def _capture_layout(self, *_args) -> None:
        self.settings["main_splitter_sizes"] = self.main_splitter.sizes()
        self.settings["left_splitter_sizes"] = self.left_splitter.sizes()

    def reset_layout(self) -> None:
        self.main_splitter.setSizes([520, 560, 470])
        self.left_splitter.setSizes([235, 590])
        self._capture_layout()
        self.log("Przywrócono domyślne proporcje paneli.")

    def _connect_ui(self) -> None:
        self.new_project_button.clicked.connect(self.create_project)
        self.open_project_button.clicked.connect(self.open_project)
        self.save_button.clicked.connect(self.save_project)
        self.checkpoint_button.clicked.connect(self.create_checkpoint)
        self.backup_button.clicked.connect(self.create_manual_backup)
        self.settings_button.clicked.connect(self.open_settings)
        self.release_button.clicked.connect(self.release_memory)
        self.layout_reset_button.clicked.connect(self.reset_layout)
        self.new_file_button.clicked.connect(self.create_file)
        self.refresh_tree_button.clicked.connect(self.refresh_tree)
        self.file_tree.doubleClicked.connect(self.open_tree_file)
        self.editor_tabs.currentChanged.connect(self._on_editor_changed)
        self.chat.send_requested.connect(lambda text, attachments: self.start_agent(text, attachments, helper=False, coding=False))
        self.chat.code_requested.connect(lambda text, attachments: self.start_agent(text, attachments, helper=False, coding=True))
        self.chat.helper_requested.connect(lambda text, attachments: self.start_agent(text, attachments, helper=True))
        self.chat.brainstorm_requested.connect(self.start_brainstorm)
        self.chat.attach_requested.connect(self.attach_files)
        self.chat.clear_requested.connect(self.clear_chat)
        self.chat.brainstorm_clear_requested.connect(self.clear_brainstorm_chat)
        self.chat.models_refresh_requested.connect(self.refresh_models)
        self.chat.auditor_send_requested.connect(self.start_auditor)
        self.chat.auditor_clear_requested.connect(self.clear_auditor_chat)
        self.chat.auditor_model_selector.currentTextChanged.connect(self._auditor_model_changed)
        self.chat.cancel_requested.connect(self.cancel_agent)
        self.preview.run_active_requested.connect(self.run_active_file)
        self.preview.run_exe_requested.connect(self.choose_and_run_exe)
        self.preview.send_console_requested.connect(self.send_console_to_agent)
        self.preview.run_command_requested.connect(self.run_user_command)
        self.preview.run_tests_requested.connect(self.run_project_tests)
        self.preview.stop_requested.connect(self.stop_process)
        self.preview.refresh_devices_requested.connect(self.refresh_devices)
        self.preview.device_action_requested.connect(self._handle_device_action)
        self.preview.screenshot_requested.connect(self.send_preview_screenshot)
        self.preview.preview_control_changed.connect(self._preview_control_changed)

    def _apply_theme(self) -> None:
        self.setStyleSheet("""
            QMainWindow, QWidget { background:#111A24; color:#DCE5EC; font-family:'Segoe UI'; font-size:9pt; }
            QMenuBar { background:#0D151E; color:#C9D6DF; padding:2px 6px; border-bottom:1px solid #253646; }
            QMenuBar::item { padding:4px 9px; background:transparent; }
            QMenuBar::item:selected, QMenu::item:selected { background:#24414A; color:#F1FBFA; }
            QMenu { background:#172531; color:#DCE5EC; border:1px solid #34505D; }
            QPushButton { background:#203440; border:1px solid #34505D; border-radius:5px; padding:5px 9px; color:#E1EBF0; }
            QPushButton:hover { background:#2B4652; border-color:#4C7280; }
            QPushButton:checked { background:#225D59; border-color:#59BDB2; color:#F1FFFD; font-weight:700; }
            QPushButton:disabled { color:#71808B; background:#192630; }
            QPushButton[compact="true"] { padding:3px 8px; min-height:23px; max-height:27px; font-size:8.5pt; }
            QPushButton#primaryButton { background:#176B67; color:#F3FFFE; font-weight:700; border:1px solid #2B9A91; }
            QPushButton#primaryButton:hover { background:#21857D; }
            QLineEdit, QComboBox, QSpinBox { background:#14232E; color:#DCE5EC; border:1px solid #34505D; border-radius:4px; padding:5px; selection-background-color:#246E70; }
            QTreeView { background:#101A24; border:1px solid #263B48; alternate-background-color:#15232E; }
            QTreeView::item { padding:3px 2px; }
            QTreeView::item:selected { background:#244A52; color:#F3FFFD; }
            QTabWidget::pane { border:1px solid #2A414D; background:#111D28; }
            QTabBar::tab { background:#192A36; color:#AFC0CA; padding:6px 10px; border:1px solid #2A414D; margin-right:2px; }
            QTabBar::tab:selected { background:#25434C; color:#8FE1D6; border-bottom:2px solid #55BDB2; }
            QSplitter::handle { background:#243B46; }
            QSplitter::handle:hover { background:#58B8B0; }
            QStatusBar { background:#0D151E; color:#AABAC4; border-top:1px solid #263B48; }
            QCheckBox { spacing:5px; color:#B9C9D2; }
            QLabel#brandLabel { font-size:13px; font-weight:800; letter-spacing:1.3px; color:#75D6C9; padding-right:7px; }
            QLabel#resourceLabel { color:#9EB8C1; font-family:Consolas; font-size:8.5pt; padding:3px 7px; background:#162833; border:1px solid #2A414D; border-radius:4px; }
            QLabel#projectPathLabel { color:#AFC4CE; }
            QLabel#mutedLabel { color:#8EA3AE; font-size:8pt; font-weight:600; }
            QLabel#panelTitle { color:#75D6C9; font-weight:800; letter-spacing:1px; padding:3px 2px; }
            QLabel#emptyStateLabel { color:#8295A1; background:#101A24; border:1px solid #263B48; }
            QFrame#diffPanel { background:#14232E; border:1px solid #2C4652; border-radius:6px; }
            QLabel#sectionLabel { color:#75D6C9; font-size:8pt; font-weight:700; }
            QPlainTextEdit#consoleOutput, QPlainTextEdit#logOutput { background:#0B131B; color:#CAD8DF; border:1px solid #263B48; border-radius:4px; font-family:Consolas; font-size:9pt; padding:5px; }
            QTextBrowser { background:#0F1A24; color:#CFDCE3; border:1px solid #263B48; border-radius:4px; padding:6px; }
        """)

    def log(self, message: str) -> None:
        stamp = time.strftime("%H:%M:%S")
        self.preview.append_log(f"[{stamp}] {message}")
        try:
            log_file = APP_ROOT / "data" / "logs" / "studio.log"
            log_file.parent.mkdir(parents=True, exist_ok=True)
            with log_file.open("a", encoding="utf-8") as handle:
                handle.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {message}\n")
        except OSError:
            pass

    def _require_project(self) -> bool:
        if not self.project.is_open:
            QMessageBox.information(self, "Brak projektu", "Najpierw utwórz lub otwórz projekt.")
            return False
        return True

    def create_project(self) -> None:
        if self._any_agent_running():
            QMessageBox.information(self, "Agent pracuje", "Nie zmieniaj projektu, gdy agent wykonuje zadanie.")
            return
        path = QFileDialog.getExistingDirectory(self, "Wybierz folder dla nowego projektu", str(Path.home()))
        if not path:
            return
        folder = Path(path)
        if any(folder.iterdir()):
            answer = QMessageBox.question(self, "Niepusty folder", "Folder nie jest pusty. Czy użyć go jako istniejącego projektu i dodać pamięć .agent?")
            if answer != QMessageBox.StandardButton.Yes:
                return
        try:
            self.project.create(folder)
            self.chat_history.clear()
            self.helper_history.clear()
            self.brainstorm_history.clear()
            self.auditor_history.clear()
            self._set_project(folder)
        except Exception as exc:
            QMessageBox.critical(self, "Błąd projektu", str(exc))

    def open_project(self) -> None:
        if self._any_agent_running():
            QMessageBox.information(self, "Agent pracuje", "Nie zmieniaj projektu, gdy agent wykonuje zadanie.")
            return
        path = QFileDialog.getExistingDirectory(self, "Otwórz folder projektu", str(Path.home()))
        if not path:
            return
        try:
            self.project.open(path)
            self._load_chat_history()
            self._set_project(Path(path))
        except Exception as exc:
            QMessageBox.critical(self, "Błąd projektu", str(exc))

    def _set_project(self, path: Path) -> None:
        self.project_label.setText(str(path))
        self.file_tree.setRootIndex(self.file_model.setRootPath(str(path)))
        self.editor_by_path.clear()
        for tab_index in reversed(range(self.editor_tabs.count())):
            old_widget = self.editor_tabs.widget(tab_index)
            self.editor_tabs.removeTab(tab_index)
            if old_widget is not None:
                old_widget.deleteLater()
        self.chat.clear_transcript()
        self.chat.set_product_brief_available(self._workshop_documents_complete())
        for item in self.chat_history[-16:]:
            if item.get("role") == "user":
                self.chat.append_user(item.get("content", ""))
            elif item.get("role") == "assistant" and item.get("agent"):
                self.chat.append_brainstorm_turn(
                    item.get("agent", "Agent"), item.get("model", "model lokalny"),
                    item.get("content", ""), moderator=bool(item.get("moderator", False)), separate=False,
                )
            elif item.get("role") == "assistant":
                self.chat.append_assistant(item.get("content", ""))
        if self.helper_history:
            self.chat.append_system("--- WĄTEK POMOCNIKA (osobna pamięć rozmowy) ---", "#8FCFC3")
        for item in self.brainstorm_history[-32:]:
            if item.get("role") == "user":
                self.chat.append_brainstorm_user(item.get("content", ""))
            elif item.get("role") == "assistant" and item.get("agent"):
                self.chat.append_brainstorm_turn(
                    item.get("agent", "Agent"), item.get("model", "model lokalny"),
                    item.get("content", ""), moderator=bool(item.get("moderator", False)), separate=True,
                )
        for item in self.helper_history[-8:]:
            if item.get("role") == "user":
                self.chat.append_user("[Pomocnik] " + item.get("content", ""))
            elif item.get("role") == "assistant":
                self.chat.append_assistant("[POMOCNIK] " + item.get("content", ""))
        self.chat.clear_auditor_transcript()
        for item in self.auditor_history[-16:]:
            if item.get("role") == "user":
                self.chat.append_auditor_user(str(item.get("content", "")))
            elif item.get("role") == "assistant":
                self.chat.append_auditor_system(str(item.get("content", "")), "#C5D8EE")
        self._load_latest_activity()
        welcome = QLabel("Projekt otwarty. Wybierz plik z drzewa po lewej lub opisz zadanie agentowi.")
        welcome.setAlignment(Qt.AlignmentFlag.AlignCenter)
        welcome.setStyleSheet("color:#7F8A9B; background:#151922;")
        self.editor_tabs.addTab(welcome, "Start")
        self.project.update_state()
        indexed = self.project.rebuild_index()
        self.log(f"Otworzono projekt: {path} · indeks plików: {indexed}")
        self.status_label.setText(f"Projekt: {path.name}")
        self._update_token_label()

    def _load_latest_activity(self) -> None:
        if not self.project.memory_dir:
            return
        tasks_dir = self.project.memory_dir / "tasks"
        try:
            candidates = sorted(tasks_dir.glob("*_activity.json"), key=lambda path: path.stat().st_mtime, reverse=True)
            if not candidates:
                return
            data = json.loads(candidates[0].read_text(encoding="utf-8"))
            self.chat.restore_activity(
                str(data.get("prompt", "")),
                str(data.get("kind", "zadanie")),
                data.get("entries", []) if isinstance(data.get("entries", []), list) else [],
            )
        except Exception as exc:
            self.log(f"Nie udało się odczytać ostatniego dziennika działań: {exc}")

    def refresh_tree(self) -> None:
        if self.project.is_open:
            self.file_model.setRootPath(str(self.project.root))
            self.file_tree.setRootIndex(self.file_model.index(str(self.project.root)))
            count = self.project.rebuild_index()
            self.log(f"Odświeżono drzewo i indeks: {count} plików.")

    def open_tree_file(self, index) -> None:
        path = Path(self.file_model.filePath(index))
        if path.is_dir():
            return
        self.open_file(path)

    def open_file(self, path: Path) -> None:
        if not path.is_file():
            return
        if path.stat().st_size > 5_000_000:
            QMessageBox.warning(self, "Duży plik", "Pliki większe niż 5 MB nie są otwierane w edytorze wersji 0.1.")
            return
        key = str(path.resolve())
        if key in self.editor_by_path:
            self.editor_tabs.setCurrentWidget(self.editor_by_path[key])
            return
        try:
            editor = CodeEditor(path)
            editor.load_file(path)
            index = self.editor_tabs.addTab(editor, path.name)
            self.editor_tabs.setTabToolTip(index, key)
            self.editor_tabs.setCurrentIndex(index)
            self.editor_by_path[key] = editor
            if path.suffix.lower() in {".html", ".htm"}:
                editor.textChanged.connect(self._schedule_live_preview_update)
                self.preview.show_editor_content(path, editor.toPlainText())
            else:
                self.preview.show_file(path)
            if self.project.is_open:
                self.project.update_state(last_file=self.project.relative(path))
            self.status_label.setText(f"Otworzono: {path.name}")
        except Exception as exc:
            QMessageBox.warning(self, "Nie można otworzyć pliku", str(exc))

    def create_file(self) -> None:
        if not self._require_project():
            return
        name, ok = QInputDialog.getText(self, "Nowy plik", "Ścieżka względna, np. src/main.py:")
        if not ok or not name.strip():
            return
        try:
            path = self.project.safe_path(name.strip())
            if path.exists():
                QMessageBox.warning(self, "Plik istnieje", "Taki plik już istnieje.")
                return
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("", encoding="utf-8")
            self.refresh_tree()
            self.open_file(path)
            self.log(f"Utworzono plik: {name}")
        except Exception as exc:
            QMessageBox.critical(self, "Błąd", str(exc))

    def active_editor(self) -> CodeEditor | None:
        widget = self.editor_tabs.currentWidget()
        return widget if isinstance(widget, CodeEditor) else None

    def _on_editor_changed(self, _index: int) -> None:
        editor = self.active_editor()
        if editor and editor.path:
            if editor.path.suffix.lower() in {".html", ".htm"}:
                self.preview.show_editor_content(editor.path, editor.toPlainText())
            else:
                self.preview.show_file(editor.path)

    def _schedule_live_preview_update(self) -> None:
        if hasattr(self, "preview_live_timer"):
            self.preview_live_timer.start()

    def _update_live_preview(self) -> None:
        editor = self.active_editor()
        if editor and editor.path and editor.path.suffix.lower() in {".html", ".htm"}:
            self.preview.show_editor_content(editor.path, editor.toPlainText())

    def close_editor_tab(self, index: int) -> None:
        widget = self.editor_tabs.widget(index)
        if isinstance(widget, CodeEditor) and widget.document().isModified():
            answer = QMessageBox.question(self, "Niezapisane zmiany", f"Zapisać zmiany w {widget.path.name if widget.path else 'pliku'}?")
            if answer == QMessageBox.StandardButton.Yes:
                try:
                    widget.save_file()
                except Exception as exc:
                    QMessageBox.warning(self, "Błąd zapisu", str(exc))
                    return
            elif answer == QMessageBox.StandardButton.Cancel:
                return
        if isinstance(widget, CodeEditor) and widget.path:
            self.editor_by_path.pop(str(widget.path.resolve()), None)
        self.editor_tabs.removeTab(index)
        widget.deleteLater()
        if self.editor_tabs.count() == 0:
            welcome = QLabel("Otwórz plik z drzewa projektu lub utwórz nowy.")
            welcome.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.editor_tabs.addTab(welcome, "Start")

    def save_project(self) -> bool:
        if not self._require_project():
            return False
        saved = 0
        for editor in list(self.editor_by_path.values()):
            if editor.document().isModified():
                try:
                    editor.save_file()
                    saved += 1
                except Exception as exc:
                    QMessageBox.critical(self, "Błąd zapisu", str(exc))
                    return False
        self.project.rebuild_index()
        self.project.update_state(last_file=(self.project.relative(self.active_editor().path) if self.active_editor() and self.active_editor().path else ""))
        self.log(f"Zapisano projekt. Zapisane otwarte pliki: {saved}.")
        self.status_label.setText("Projekt zapisany")
        return True

    def create_checkpoint(self) -> None:
        if not self._require_project():
            return
        if not self.save_project():
            return
        root = self.project.require_root()
        try:
            git = shutil_which("git")
            if not git:
                QMessageBox.warning(self, "Git nie jest dostępny", "Nie znaleziono git.exe w PATH. Zainstaluj Git for Windows, aby tworzyć punkty przywracania.")
                return
            commands = [
                [git, "init"],
                [git, "config", "user.name", "Local Code Studio"],
                [git, "config", "user.email", "local-code-studio@localhost"],
                [git, "add", "-A"],
            ]
            for command in commands:
                result = subprocess.run(command, cwd=root, capture_output=True, text=True, timeout=30)
                if result.returncode != 0:
                    raise RuntimeError(result.stderr.strip() or result.stdout.strip())
            message, ok = QInputDialog.getText(self, "Punkt przywracania", "Opis zmian:", text="Punkt przywracania Local Code Studio")
            if not ok:
                return
            result = subprocess.run([git, "commit", "-m", message or "Checkpoint"], cwd=root, capture_output=True, text=True, timeout=60)
            if result.returncode != 0 and "nothing to commit" not in (result.stdout + result.stderr).lower():
                raise RuntimeError(result.stderr.strip() or result.stdout.strip())
            self.log("Utworzono punkt przywracania Git.")
            QMessageBox.information(self, "Git", "Punkt przywracania został utworzony (lub nie było nowych zmian).")
        except Exception as exc:
            QMessageBox.warning(self, "Błąd Git", str(exc))

    def create_manual_backup(self) -> None:
        if self.agent_worker and self.agent_worker.isRunning():
            QMessageBox.information(self, "Agent pracuje", "Utwórz backup po zakończeniu bieżącego zadania agenta.")
            return
        if not self._require_project():
            return
        if not self.save_project():
            return
        try:
            archive = self.project.create_manual_backup()
            size_mb = archive.stat().st_size / (1024 * 1024)
            self.log(f"Utworzono ręczny backup projektu: {archive.name} ({size_mb:.1f} MB)")
            QMessageBox.information(
                self,
                "Backup projektu",
                f"Kopia projektu została utworzona.\n\n{archive}\n\nRozmiar: {size_mb:.1f} MB\n\nBackup znajduje się wewnątrz projektu w .agent/backups/manual.",
            )
        except Exception as exc:
            QMessageBox.critical(self, "Nie udało się utworzyć backupu", str(exc))

    def attach_files(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Wybierz pliki do analizy (także spoza projektu)",
            str(self.project.root or Path.home()),
            "Wszystkie pliki (*.*)",
        )
        if not paths:
            return
        attachments: list[tuple[str, str]] = []
        for raw_path in paths[:10]:
            path = Path(raw_path).expanduser().resolve()
            try:
                if not path.is_file():
                    attachments.append((str(path), "[Nie znaleziono pliku.]"))
                    continue
                if path.suffix.casefold() in IMAGE_EXTENSIONS:
                    if path.stat().st_size > MAX_ATTACHMENT_BYTES:
                        attachments.append((str(path), f"[Obraz przekracza limit {MAX_ATTACHMENT_BYTES // 1_000_000} MB.]"))
                    else:
                        try:
                            image_data = encode_image_for_vision(path)
                        except Exception:
                            # Keep PNG/JPEG/WebP fallback if Pillow is temporarily unavailable.
                            if path.suffix.casefold() not in {".png", ".jpg", ".jpeg", ".webp"}:
                                raise
                            image_data = path.read_bytes()
                        image_b64 = base64.b64encode(image_data).decode("ascii")
                        attachments.append((str(path), "__IMAGE_BASE64__:" + image_b64))
                    continue
                # Documents, source, archives, spreadsheets and databases are extracted
                # through one guarded reader; the tool can retrieve larger selected files in slices.
                if path.stat().st_size > MAX_ATTACHMENT_BYTES:
                    preview = (
                        f"PLIK: {path.name}\nŚCIEŻKA: {path}\n"
                        f"[Plik przekracza limit bezpośredniego odczytu {MAX_ATTACHMENT_BYTES // 1_000_000} MB. "
                        "Zmniejsz/podziel plik lub wybierz wybrane fragmenty.]"
                    )
                else:
                    preview = load_attachment_preview(path, max_chars=8_000)
                attachments.append((str(path), preview))
            except Exception as exc:
                attachments.append((str(path), f"[Nie udało się przygotować podglądu: {exc}]"))
        self.chat.set_attachments(attachments)
        self.log(f"Dodano pliki do analizy: {len(attachments)} (mogą znajdować się poza katalogiem projektu).")

    def clear_chat(self) -> None:
        if self._any_agent_running():
            QMessageBox.information(self, "Agent pracuje", "Najpierw zakończ lub anuluj bieżące zadanie. Nie można czyścić aktywnego kontekstu.")
            return
        archived = archive_active_task(self.project.memory_dir) if self.project.memory_dir else False
        self.chat_history.clear()
        self.helper_history.clear()
        self.brainstorm_history.clear()
        self.auditor_history.clear()
        self.chat.clear_transcript()
        self._save_chat_history()
        self._save_helper_history()
        self._save_brainstorm_history()
        self._save_auditor_history()
        note = " Wstrzymane zadanie przeniesiono do archiwum; nie zostanie automatycznie wznowione." if archived else ""
        self.chat.append_system("Rozmowy wyczyszczone. Nowa rozmowa zaczyna się bez automatycznego wznawiania starych zadań." + note, "#8FCFC3")
        self.log("Wyczyszczono wszystkie rozmowy projektu. Poprzednie zadanie nie będzie automatycznie kontynuowane." + note)

    def clear_brainstorm_chat(self) -> None:
        self.brainstorm_history.clear()
        self.chat.clear_brainstorm_requested()
        self._save_brainstorm_history()
        self.log("Wyczyszczono osobny czat burzy mózgów; pamięć i kod projektu pozostały bez zmian.")

    def clear_auditor_chat(self) -> None:
        if self.auditor_worker and self.auditor_worker.isRunning():
            QMessageBox.information(self, "Audyt trwa", "Anuluj audyt przed wyczyszczeniem rozmowy audytora.")
            return
        self.auditor_history.clear()
        self.chat.clear_auditor_transcript()
        self._save_auditor_history()
        self.log("Wyczyszczono rozmowę audytora; pliki projektu pozostały bez zmian.")

    def _load_chat_history(self) -> None:
        self.chat_history = []
        self.helper_history = []
        self.brainstorm_history = []
        self.auditor_history = []
        if not self.project.memory_dir:
            return
        conversation_dir = self.project.memory_dir / "conversations"
        loaders = (
            ("current.json", "chat_history", 24),
            ("helper.json", "helper_history", 24),
            ("brainstorm.json", "brainstorm_history", 48),
            ("auditor.json", "auditor_history", 32),
        )
        for filename, attr, limit in loaders:
            try:
                data = json.loads((conversation_dir / filename).read_text(encoding="utf-8"))
                setattr(self, attr, data.get("messages", [])[-limit:])
            except Exception:
                setattr(self, attr, [])
        self.chat.set_product_brief_available(self._workshop_documents_complete())

    def _save_brainstorm_history(self) -> None:
        if not self.project.memory_dir:
            return
        path = self.project.memory_dir / "conversations" / "brainstorm.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"updated_at": time.strftime("%Y-%m-%d %H:%M:%S"), "messages": self.brainstorm_history[-48:]}, ensure_ascii=False, indent=2), encoding="utf-8")

    def _save_helper_history(self) -> None:
        if not self.project.memory_dir:
            return
        path = self.project.memory_dir / "conversations" / "helper.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"updated_at": time.strftime("%Y-%m-%d %H:%M:%S"), "messages": self.helper_history[-24:]}, ensure_ascii=False, indent=2), encoding="utf-8")

    def _save_chat_history(self) -> None:
        if not self.project.memory_dir:
            return
        path = self.project.memory_dir / "conversations" / "current.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"updated_at": time.strftime("%Y-%m-%d %H:%M:%S"), "messages": self.chat_history[-24:]}, ensure_ascii=False, indent=2), encoding="utf-8")

    def _save_auditor_history(self) -> None:
        if not self.project.memory_dir:
            return
        path = self.project.memory_dir / "conversations" / "auditor.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"updated_at": time.strftime("%Y-%m-%d %H:%M:%S"), "messages": self.auditor_history[-32:]}, ensure_ascii=False, indent=2), encoding="utf-8")

    def _auditor_model_changed(self, model: str) -> None:
        if model:
            self.settings["auditor_model"] = model
            self._save_settings()

    def _workshop_documents_complete(self) -> bool:
        if not self.project.memory_dir:
            return False
        for key, filename in (
            ("product_brief", "PRODUCT_BRIEF.md"),
            ("technical_blueprint", "TECHNICAL_BLUEPRINT.md"),
            ("mvp_roadmap", "MVP_ROADMAP.md"),
        ):
            path = self.project.memory_dir / filename
            if not path.is_file():
                return False
            try:
                if validate_workshop_document(key, path.read_text(encoding="utf-8", errors="replace")):
                    return False
            except OSError:
                return False
        return True

    def _any_agent_running(self) -> bool:
        return bool(
            (self.agent_worker and self.agent_worker.isRunning())
            or (self.brainstorm_worker and self.brainstorm_worker.isRunning())
            or (self.auditor_worker and self.auditor_worker.isRunning())
        )

    def _set_agent_busy(self, busy: bool) -> None:
        self.new_project_button.setEnabled(not busy)
        self.open_project_button.setEnabled(not busy)
        self.chat.send_button.setEnabled(not busy)
        self.chat.code_button.setEnabled(not busy)
        self.chat.helper_button.setEnabled(not busy)
        self.chat.brainstorm_button.setEnabled(not busy)
        self.chat.helper_enabled.setEnabled(not busy)
        self.chat.allow_run.setEnabled(not busy)
        self.chat.brainstorm_send_button.setEnabled(not busy)
        self.chat.brainstorm_cancel_button.setEnabled(busy)
        self.chat.auditor_send_button.setEnabled(not busy)
        self.chat.auditor_cancel_button.setEnabled(busy and bool(self.auditor_worker and self.auditor_worker.isRunning()))
        self.chat.auditor_model_selector.setEnabled(not busy)
        self.chat.cancel_button.setEnabled(busy)

    def _prepare_open_editors(self) -> bool:
        # Save editor buffers so every agent inspects exactly what is visible in the IDE.
        for editor in list(self.editor_by_path.values()):
            if editor.document().isModified():
                try:
                    editor.save_file()
                except Exception as exc:
                    QMessageBox.warning(self, "Nie udało się zapisać pliku", str(exc))
                    return False
        return True

    def start_agent(self, text: str, attachments: list[tuple[str, str]], helper: bool = False, coding: bool = False) -> None:
        if not self._require_project():
            return
        auto_continue = str(text or "").strip() == "__AUTO_CONTINUE_FROM_PROJECT__"
        if coding and (not str(text or "").strip() or auto_continue):
            if attachments:
                text = (
                    "Na podstawie jawnie dołączonych plików oraz dotychczasowej rozmowy przygotuj i wykonaj "
                    "uzgodnioną implementację. Najpierw odczytaj załączniki, ustal zakres zmian i kontynuuj bez pytania "
                    "o dodatkowy tekst. Nie uruchamiaj programu bez osobnego polecenia."
                )
            else:
                text = build_code_continuation_prompt(self.chat_history, self.project.root)
                if not text:
                    self.chat.append_system(
                        "Nie ma jeszcze polecenia, dokumentów warsztatu ani zapisanego zadania do kontynuacji. "
                        "Najpierw opisz zadanie przyciskiem Wyślij lub przygotuj warsztat projektu."
                    , "#E7B86A")
                    return
                self.chat.append_system(
                    "Przywrócono kontekst poprzedniej rozmowy/zadania. Agent będzie kontynuował od kolejnego "
                    "niewykonanego etapu — bez potrzeby wpisywania tekstu.", "#8FCFC3"
                )
        if self._any_agent_running():
            QMessageBox.information(self, "Agent pracuje", "Poczekaj na zakończenie aktualnego zadania albo użyj przycisku Anuluj.")
            return
        if not self._prepare_open_editors():
            return

        # Optional two-agent conversation in the main chat. It is read-only and
        # deliberately separate from implementation tools.
        if not helper and not coding and self.chat.helper_enabled.isChecked():
            self._start_discussion(text, attachments, agent_count=2, destination="main")
            return

        model = self.settings["helper_model"] if helper else self.settings["main_model"]
        # Sending a message always stays conversational; only the dedicated Koduj button enables writes.
        build_mode = bool(coding and not helper)
        explicit_run_request = should_allow_run(text) and not helper
        allow_run = self.chat.allow_run.isChecked() and not helper
        run_mode = explicit_run_request and allow_run
        self._current_activity_id = time.strftime("%Y%m%d_%H%M%S") + f"_{time.time_ns() % 1_000_000:06d}"
        self.chat.begin_activity(text, "Rozmowa z pomocnikiem" if helper else ("Implementacja na polecenie" if build_mode else "Rozmowa / analiza"))
        self.chat.append_activity(f"Model wybrany do zadania: {model}")
        self.chat.append_activity("Kodowanie: " + ("włączone na podstawie polecenia" if build_mode else "zablokowane — tryb rozmowy"))
        self.chat.append_activity("Uruchamianie: " + ("polecono w tej wiadomości; wymaga potwierdzenia" if run_mode else ("wyłączone przełącznikiem" if explicit_run_request and not allow_run else "zablokowane do czasu wyraźnego polecenia")))
        self.chat.start_assistant_message(model, helper)
        startup_note = (
            "Tryb rozmowy: nie zmieniam plików. Wydaj polecenie typu „stwórz”, „dodaj” lub „napraw”, aby rozpocząć kodowanie."
            if not helper and not build_mode else
            ("Przygotowuję implementację zgodnie z poleceniem. Zmiany plików będą raportowane bez okien diff." if build_mode else "Łączę się z lokalnym pomocnikiem…")
        )
        if explicit_run_request and not allow_run:
            startup_note += " Przełącznik Uruchamianie jest OFF — włącz go i ponów polecenie, aby pozwolić na wykonanie programu."
        self.chat.append_system(startup_note)
        self.status_label.setText(f"Agent pracuje: {model}")
        self.model_status.setText(f"Model: {model}")
        self.agent_worker = AgentWorker(
            client=self.client,
            project=self.project,
            runner=self.runner,
            model=model,
            helper_model=self.settings["helper_model"],
            helper_mode=helper,
            user_text=text,
            history=self.helper_history if helper else self.chat_history,
            attachments=attachments,
            allow_run=allow_run,
            num_ctx=int(self.settings["num_ctx"]),
            keep_alive=str(self.settings["keep_alive"]),
            allow_preview_control=self.preview.allow_control.isChecked() and not helper,
            build_mode=build_mode,
            run_mode=run_mode,
        )
        self.agent_worker.token.connect(self.chat.append_stream_token)
        self.agent_worker.usage.connect(self._record_token_usage)
        self.agent_worker.context_usage.connect(self.chat.set_context_usage)
        self.agent_worker.preview_action_requested.connect(self._handle_preview_action)
        self.agent_worker.status.connect(self._agent_status)
        self.agent_worker.approval_requested.connect(self._handle_approval)
        self.agent_worker.tool_event.connect(self._agent_tool_event)
        self.agent_worker.file_changed.connect(self._agent_file_changed)
        self.agent_worker.completed.connect(lambda answer, task_id: self._agent_completed(answer, task_id, text, helper))
        self.agent_worker.failed.connect(self._agent_failed)
        self.agent_worker.start()
        self._set_agent_busy(True)

    def start_auditor(self, model: str, text: str, attachments: list[tuple[str, str]]) -> None:
        """Start the read-only, conversational project auditor in its own tab/history."""
        if not self._require_project():
            self.chat.append_auditor_system("Najpierw otwórz projekt.", "#F08A8A")
            return
        if self._any_agent_running():
            self.chat.append_auditor_system(
                "Inny agent już pracuje. Aby nie uruchamiać modeli równolegle na GPU, poczekaj na jego zakończenie.",
                "#E7B86A",
            )
            return
        if not self._prepare_open_editors():
            self.chat.append_auditor_system("Nie udało się zapisać otwartych buforów edytora. Audyt nie został uruchomiony.", "#F08A8A")
            return
        selected_model = (model or self.settings.get("auditor_model") or self.settings["main_model"]).strip()
        previous_history = [dict(item) for item in self.auditor_history[-16:]]
        prompt = str(text or "").strip() or "Wykonaj ogólny audyt projektu: oceń etap, plan, składnię, literówki i najbliższe kroki."
        filenames = [Path(name).name for name, _ in attachments]
        self.auditor_history.append({"role": "user", "content": prompt, "attachments": filenames})
        self._save_auditor_history()
        self._current_activity_id = time.strftime("%Y%m%d_%H%M%S") + f"_{time.time_ns() % 1_000_000:06d}"
        self.chat.start_auditor_message(selected_model)
        self.chat.append_auditor_system("Łączę się z Ollama i przygotowuję kontekst projektu do audytu…")
        self.status_label.setText(f"Audytor pracuje: {selected_model}")
        self.auditor_worker = AuditorWorker(
            client=self.client,
            project=self.project,
            model=selected_model,
            user_text=prompt,
            history=previous_history,
            main_history=self.chat_history,
            helper_history=self.helper_history,
            brainstorm_history=self.brainstorm_history,
            attachments=attachments,
            num_ctx=int(self.settings.get("num_ctx", 8192)),
        )
        self.auditor_worker.token.connect(self.chat.append_auditor_token)
        self.auditor_worker.status.connect(self._auditor_status)
        self.auditor_worker.activity.connect(self._auditor_activity)
        self.auditor_worker.usage.connect(self._record_token_usage)
        self.auditor_worker.context_usage.connect(self.chat.set_context_usage)
        self.auditor_worker.completed.connect(self._auditor_completed)
        self.auditor_worker.failed.connect(self._auditor_failed)
        self.auditor_worker.start()
        self._set_agent_busy(True)

    def _auditor_status(self, text: str) -> None:
        self.status_label.setText(text)
        self.log(text)
        self.chat.append_auditor_system(text, "#9AB8D8")

    def _auditor_activity(self, text: str) -> None:
        self.log(text)
        self.chat.append_activity(text)
        self.chat.append_auditor_system(text, "#AFC4D7")

    def _auditor_completed(self, answer: str) -> None:
        self.chat.finish_auditor_stream()
        self.auditor_history.append({"role": "assistant", "content": answer, "model": self.settings.get("auditor_model", "")})
        self.auditor_history[:] = self.auditor_history[-32:]
        self._save_auditor_history()
        self.chat.append_auditor_system("Audyt zakończony. Możesz zadać pytanie uzupełniające.", "#8FCFC3")
        self._set_agent_busy(False)
        self.status_label.setText("Audyt projektu zakończony")
        self.log("Audytor zakończył analizę projektu.")

    def _auditor_failed(self, error: str) -> None:
        self.chat.finish_auditor_stream()
        self.chat.append_auditor_system(f"Błąd audytora: {error}", "#F08A8A")
        self.auditor_history.append({"role": "assistant", "content": f"Audyt przerwany: {error}"})
        self.auditor_history[:] = self.auditor_history[-32:]
        self._save_auditor_history()
        self._set_agent_busy(False)
        self.status_label.setText("Audytor zakończył pracę z błędem")
        self.log(f"Audytor: {error}")

    def start_brainstorm(
        self, text: str, attachments: list[tuple[str, str]], agent_count: int = 3,
        participant_models: list[str] | None = None, moderator_model: str | None = None,
        debate_rounds: int = 1,
    ) -> None:
        self._start_discussion(
            text, attachments, agent_count=agent_count, destination="brainstorm",
            participant_models=participant_models, moderator_model=moderator_model,
            debate_rounds=debate_rounds,
        )

    def _start_discussion(
        self, text: str, attachments: list[tuple[str, str]], agent_count: int, destination: str,
        participant_models: list[str] | None = None, moderator_model: str | None = None,
        debate_rounds: int = 1,
    ) -> None:
        if not self._require_project():
            return
        if self._any_agent_running():
            QMessageBox.information(self, "Agent pracuje", "Poczekaj na zakończenie aktualnego zadania.")
            return
        if not self._prepare_open_editors():
            return
        self._brainstorm_destination = destination
        if destination == "brainstorm" and participant_models:
            self.settings["brainstorm_models"] = list(participant_models[:3])
            # Agent 1 is also the Product Owner who closes the workshop.
            self.settings["brainstorm_moderator_model"] = participant_models[0]
            self.settings["brainstorm_rounds"] = 1
            self._save_settings()
        self._current_activity_id = time.strftime("%Y%m%d_%H%M%S") + f"_{time.time_ns() % 1_000_000:06d}"
        self._brainstorm_turns = []
        if destination == "brainstorm":
            target_history = self.brainstorm_history
            previous_conversation = [dict(item) for item in target_history[-12:]]
            self.chat.begin_activity(text, "Warsztat projektowania aplikacji · 3 role")
            self.chat.append_brainstorm_system(
                "Rozpoczynam 4-etapowy warsztat: Product Owner definiuje problem i ograniczenia → "
                "Researcher generuje możliwości → Prototyper ocenia wykonalność i szkicuje MVP → "
                "Product Owner wybiera 2–3 kierunki i zapisuje Product Brief. Warsztat jest opcjonalny i nie koduje."
            )
        else:
            target_history = self.chat_history
            previous_conversation = [dict(item) for item in target_history[-10:]]
            self.chat.begin_activity(text, "Rozmowa głównego agenta z pomocnikiem")
            self.chat.append_system("Dołączono agenta pomocniczego. Oba modele omówią pytanie między sobą; ta dyskusja nie zmienia plików.", "#8FCFC3")
        target_history.append({"role": "user", "content": text})
        self.chat.append_activity("Uczestnicy pracują kolejno, aby nie ładować kilku modeli jednocześnie do VRAM.")
        self.status_label.setText("Dyskusja wieloagentowa: przygotowuję kontekst projektu…")
        self.brainstorm_worker = BrainstormWorker(
            client=self.client,
            project=self.project,
            idea=text,
            attachments=attachments,
            main_model=self.settings["main_model"],
            helper_model=self.settings["helper_model"],
            num_ctx=int(self.settings["num_ctx"]),
            agent_count=agent_count,
            conversation_history=previous_conversation,
            participant_models=participant_models,
            moderator_model=moderator_model,
            request_timeout=300,
            debate_rounds=1,
            workflow_mode="product_design" if destination == "brainstorm" else "helper_chat",
        )
        self._current_activity_id = self.brainstorm_worker.task_id
        self.brainstorm_worker.models_resolved.connect(self._brainstorm_models_resolved)
        self.brainstorm_worker.status.connect(self._discussion_status)
        self.brainstorm_worker.activity.connect(self._discussion_activity)
        self.brainstorm_worker.turn_completed.connect(self._discussion_turn_completed)
        self.brainstorm_worker.usage.connect(self._record_token_usage)
        self.brainstorm_worker.context_usage.connect(self.chat.set_context_usage)
        self.brainstorm_worker.completed.connect(lambda task_id: self._brainstorm_completed(task_id, text))
        self.brainstorm_worker.failed.connect(self._brainstorm_failed)
        self.brainstorm_worker.start()
        self._set_agent_busy(True)

    def _brainstorm_models_resolved(self, participant_models: list, moderator_model: str) -> None:
        role_names = (
            ["Agent 1 — Moderator / Product Owner", "Agent 2 — Eksplorator / Kreatywny Researcher", "Agent 3 — Krytyk / Feasibility & Prototyper"]
            if self._brainstorm_destination == "brainstorm"
            else ["Agent główny", "Agent pomocniczy"]
        )
        assignments = [
            f"{role_names[index] if index < len(role_names) else f'Uczestnik {index + 1}'}: {model}"
            for index, model in enumerate(participant_models)
        ]
        if self._brainstorm_destination != "brainstorm":
            assignments.append(f"Podsumowanie: {moderator_model}")
        message = "Przydział modeli — " + "; ".join(assignments)
        self.chat.append_activity(message)
        if self._brainstorm_destination == "brainstorm":
            self.chat.append_brainstorm_system(message)
        else:
            self.chat.append_progress(message)

    def _discussion_status(self, text: str) -> None:
        self.status_label.setText(text)
        self.log(text)
        self.chat.append_activity(text)
        if self._brainstorm_destination == "brainstorm":
            self.chat.append_brainstorm_system(text, "#9FAFB8")
        else:
            self.chat.append_progress(text)

    def _discussion_activity(self, text: str) -> None:
        self.log(text)
        self.chat.append_activity(text)
        if self._brainstorm_destination == "brainstorm":
            self.chat.append_brainstorm_system("▸ " + text, "#9FAFB8")
        else:
            self.chat.append_progress(text)

    def _discussion_turn_completed(self, agent: str, model: str, message: str) -> None:
        moderator = agent.startswith("Moderator") or "wybór 2–3 kierunków" in agent.casefold()
        separate = self._brainstorm_destination == "brainstorm"
        self.chat.append_brainstorm_turn(agent, model, message, moderator=moderator, separate=separate)
        self._brainstorm_turns.append({"agent": agent, "model": model, "content": message, "moderator": moderator})
        target_history = self.brainstorm_history if separate else self.chat_history
        target_history.append({
            "role": "assistant", "agent": agent, "model": model,
            "content": message, "moderator": moderator, "kind": "brainstorm",
        })
        self.chat.append_activity(f"Widoczna wypowiedź: {agent} ({model})")

    def _save_activity_log(self, task_id: str, prompt: str, kind: str, status: str) -> None:
        if not self.project.memory_dir:
            return
        try:
            tasks_dir = self.project.memory_dir / "tasks"
            tasks_dir.mkdir(parents=True, exist_ok=True)
            path = tasks_dir / f"{task_id}_activity.json"
            data = {
                "task_id": task_id,
                "kind": kind,
                "prompt": prompt,
                "status": status,
                "entries": self.chat.get_activity_entries(),
                "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as exc:
            self.log(f"Nie udało się zapisać dziennika działań: {exc}")

    def _brainstorm_completed(self, task_id: str, prompt: str) -> None:
        separate = self._brainstorm_destination == "brainstorm"
        target_history = self.brainstorm_history if separate else self.chat_history
        if separate:
            docs_complete = self._workshop_documents_complete()
            self.chat.set_product_brief_available(docs_complete)
            message = (
                ("Warsztat zakończony. Trzy dokumenty przeszły kontrolę kompletności: "
                 if docs_complete else "Warsztat zakończony, ale dokumenty są niekompletne. Nie przekazuję ich jeszcze do kodowania: ")
                + ".agent/PRODUCT_BRIEF.md, .agent/TECHNICAL_BLUEPRINT.md i .agent/MVP_ROADMAP.md. "
                + f"Pełny zapis dyskusji: .agent/tasks/{task_id}_brainstorm.json. "
                + ("Aby przekazać kompletny plan do głównego agenta, kliknij „Przekaż plan do Agenta”, "
                   if docs_complete else "Uzupełnij dokumenty warsztatu i uruchom kontrolę ponownie; przekazanie do kodowania jest zablokowane. ")
                + "Implementację rozpocznij osobnym przyciskiem „Koduj”."
            )
            self.chat.append_brainstorm_system(message, "#8FCFC3")
        else:
            self.chat.append_system("Dyskusja głównego agenta z pomocnikiem zakończona. Możesz teraz wydać osobne polecenie kodowania.", "#8FCFC3")
        self.chat.append_activity("Dyskusja zakończona; moderator przygotował wspólny wniosek.")
        target_history[:] = target_history[-48:]
        self._save_chat_history() if not separate else self._save_brainstorm_history()
        self._save_activity_log(task_id, prompt, "multi_agent_brainstorm" if separate else "inline_helper_discussion", "completed")
        self._set_agent_busy(False)
        self.status_label.setText("Warsztat produktu zakończony" if separate else "Dyskusja pomocnika zakończona")
        self.log("Warsztat/dyskusja zakończona. Wynik zapisano w pamięci projektu.")
        self.refresh_tree()

    def _brainstorm_failed(self, error: str) -> None:
        separate = self._brainstorm_destination == "brainstorm"
        if separate:
            self.chat.append_brainstorm_system(f"Dyskusja przerwana lub zakończona błędem: {error}", "#F08A8A")
        else:
            self.chat.append_system(f"Dyskusja pomocnika zakończona błędem: {error}", "#F08A8A")
        self.chat.append_activity("Dyskusja nie zakończyła się prawidłowo: " + error)
        self._save_chat_history() if not separate else self._save_brainstorm_history()
        self._save_activity_log(self._current_activity_id or time.strftime("%Y%m%d_%H%M%S"), "", "multi_agent_brainstorm" if separate else "inline_helper_discussion", "failed")
        self._set_agent_busy(False)
        self.status_label.setText("Dyskusja zakończona z błędem")
        self.log(f"Dyskusja wieloagentowa: {error}")

    def reset_project_data(self) -> None:
        if not self._require_project():
            return
        if self._any_agent_running():
            QMessageBox.information(self, "Agent pracuje", "Nie można czyścić projektu podczas działania agenta.")
            return

        dialog = QDialog(self)
        dialog.setWindowTitle("Wyczyść projekt i zacznij od nowa")
        dialog.setMinimumWidth(540)
        box = QVBoxLayout(dialog)
        intro = QLabel(
            "Ta operacja wyczyści pamięć AI, rozmowę główną i pomocnika, zadania, dzienniki działań, "
            "indeks oraz statystyki tokenów bieżącego projektu. Folder projektu pozostanie otwarty."
        )
        intro.setWordWrap(True)
        box.addWidget(intro)
        backup_check = QCheckBox("Utwórz backup przed czyszczeniem (zalecane)")
        backup_check.setChecked(True)
        box.addWidget(backup_check)
        delete_files_check = QCheckBox("Usuń również pliki źródłowe i konfigurację projektu")
        delete_files_check.setToolTip("Usuwa pliki kodu i konfiguracji z katalogu projektu. Zachowuje .venv, venv, env, node_modules, .git oraz katalog .agent z backupami.")
        box.addWidget(delete_files_check)
        details = QLabel(
            "Domyślnie kod pozostaje bez zmian. Po zaznaczeniu usuwania plików zostaną zachowane "
            "środowiska (.venv/venv/env, node_modules), historia Git (.git) i backupy (.agent/backups)."
        )
        details.setWordWrap(True)
        details.setStyleSheet("color:#9EB8C1; font-size:11px;")
        box.addWidget(details)
        box.addWidget(QLabel("Aby potwierdzić, wpisz dokładnie: WYCZYŚĆ"))
        phrase = QLineEdit()
        phrase.setPlaceholderText("WYCZYŚĆ")
        box.addWidget(phrase)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Anuluj")
        accept = QPushButton("Wyczyść projekt")
        accept.setObjectName("primaryButton")
        accept.setEnabled(False)
        phrase.textChanged.connect(lambda value: accept.setEnabled(value.strip() == "WYCZYŚĆ"))
        cancel.clicked.connect(dialog.reject)
        accept.clicked.connect(dialog.accept)
        buttons.addWidget(cancel)
        buttons.addWidget(accept)
        box.addLayout(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        if not self.save_project():
            return
        root = self.project.require_root()
        try:
            backup_path = self.project.reset_project(
                create_backup=backup_check.isChecked(),
                delete_source_files=delete_files_check.isChecked(),
            )
            self.chat_history.clear()
            self.helper_history.clear()
            self.brainstorm_history.clear()
            self.editor_by_path.clear()
            for tab_index in reversed(range(self.editor_tabs.count())):
                old_widget = self.editor_tabs.widget(tab_index)
                self.editor_tabs.removeTab(tab_index)
                if old_widget is not None:
                    old_widget.deleteLater()
            welcome = QLabel("Projekt wyczyszczony. Możesz zacząć od nowa.")
            welcome.setAlignment(Qt.AlignmentFlag.AlignCenter)
            welcome.setObjectName("emptyStateLabel")
            self.editor_tabs.addTab(welcome, "Start")
            self.chat.clear_transcript()
            self.chat.set_product_brief_available(False)
            self.preview.web_preview.show_message(
                "<div style='font-family:Segoe UI;color:#aab8c5;padding:18px'>"
                "<h3>Projekt wyczyszczony</h3><p>Podgląd jest gotowy dla nowego projektu.</p></div>"
            )
            self._save_chat_history()
            self._save_helper_history()
            self._save_brainstorm_history()
            self.file_model.setRootPath(str(root))
            self.file_tree.setRootIndex(self.file_model.index(str(root)))
            count = self.project.rebuild_index()
            self._update_token_label()
            self.status_label.setText("Projekt wyczyszczony – gotowy do pracy od nowa")
            self.log(f"Zresetowano pamięć i rozmowy projektu: {root}; indeks: {count} plików.")
            if backup_path:
                QMessageBox.information(self, "Projekt wyczyszczony", f"Pamięć AI i rozmowy zostały wyczyszczone.\n\nBackup: {backup_path}")
            else:
                QMessageBox.information(self, "Projekt wyczyszczony", "Pamięć AI i rozmowy zostały wyczyszczone. Backup nie został utworzony.")
        except Exception as exc:
            QMessageBox.critical(self, "Błąd czyszczenia projektu", str(exc))

    def _agent_file_changed(self, relative_path: str) -> None:
        try:
            path = self.project.safe_path(relative_path)
            key = str(path.resolve())
            editor = self.editor_by_path.get(key)
            if editor and path.exists():
                editor.load_file(path)
                self.log(f"Odświeżono otwarty edytor po zmianie agenta: {relative_path}")
                self.chat.append_activity(f"Odświeżono edytor po zapisie agenta: {relative_path}")
            self.refresh_tree()
            if path.exists():
                if editor and editor.path and editor.path.suffix.lower() in {".html", ".htm"}:
                    self.preview.show_editor_content(path, editor.toPlainText())
                else:
                    self.preview.refresh_if_matches(path)
        except Exception as exc:
            self.log(f"Nie udało się odświeżyć podglądu pliku: {exc}")

    def _preview_control_changed(self, enabled: bool) -> None:
        state = "WŁĄCZONE" if enabled else "WYŁĄCZONE"
        self.log(f"Sterowanie podglądem przez agenta: {state}.")
        if enabled:
            self.status_label.setText("Agent może klikać i wpisywać w osadzonym podglądzie")
        else:
            self.status_label.setText("Sterowanie podglądem przez agenta wyłączone")

    def _handle_preview_action(self, request: PreviewActionRequest) -> None:
        """Execute a requested browser action on the GUI thread, never in the worker."""
        if not self.preview.preview_supports_automation:
            request.resolve("Brak Qt WebEngine. Zainstaluj PySide6-WebEngine i uruchom ponownie aplikację.")
            return
        if request.action in {"click", "type"} and not self.preview.allow_control.isChecked():
            request.resolve("Sterowanie podglądem zostało wyłączone przez użytkownika.")
            return
        try:
            if request.action == "screenshot":
                image_b64 = self.preview.capture_screenshot()
                request.resolve("PREVIEW_SCREENSHOT_B64:" + image_b64)
                self.log("Agent wykonał zrzut ekranu aktualnego podglądu.")
                return
            if request.action == "inspect":
                script = build_inspect_script()
            elif request.action == "click":
                script = build_click_script(str(request.args.get("selector", "")))
            elif request.action == "type":
                script = build_type_script(
                    str(request.args.get("selector", "")),
                    str(request.args.get("text", "")),
                )
            else:
                request.resolve(f"Nieznana akcja podglądu: {request.action}")
                return
        except ValueError as exc:
            request.resolve(f"Odmowa wykonania akcji: {exc}")
            return
        except Exception as exc:
            request.resolve(f"Nie udało się wykonać akcji podglądu: {exc}")
            return

        def completed(result) -> None:
            try:
                if isinstance(result, (dict, list)):
                    response = json.dumps(result, ensure_ascii=False)
                else:
                    response = str(result) if result is not None else "Podgląd nie zwrócił danych."
                request.resolve(response[:14000])
                self.log(f"Agent – akcja podglądu '{request.action}' zakończona.")
            except Exception as exc:
                request.resolve(f"Nie udało się odczytać wyniku podglądu: {exc}")

        try:
            self.preview.run_javascript(script, completed)
            self.status_label.setText(f"Agent korzysta z podglądu: {request.action}")
        except Exception as exc:
            request.resolve(f"Nie udało się uruchomić skryptu w podglądzie: {exc}")

    def send_preview_screenshot(self) -> None:
        if not self._require_project():
            return
        if self.agent_worker and self.agent_worker.isRunning():
            QMessageBox.information(self, "Agent pracuje", "Zrzut możesz wysłać po zakończeniu bieżącego zadania.")
            return
        try:
            image_b64 = self.preview.capture_screenshot()
            attachments = [("preview_screenshot.png", "__IMAGE_BASE64__:" + image_b64)]
            prompt = (
                "Przeanalizuj aktualny zrzut ekranu aplikacji widocznej w podglądzie. "
                "Opisz zauważone problemy wizualne i funkcjonalne. Nie zmieniaj plików, dopóki nie przedstawisz diagnozy."
            )
            self.chat.append_user(prompt, ["preview_screenshot.png"])
            self.start_agent(prompt, attachments, helper=False)
            self.log("Przekazano zrzut ekranu podglądu do głównego agenta.")
        except Exception as exc:
            QMessageBox.warning(self, "Nie udało się zrobić zrzutu", str(exc))

    def _agent_status(self, text: str) -> None:
        self.status_label.setText(text)
        self.log(text)
        self.chat.append_activity(text)
        # Show concise, real activity inline as well; users should not need to
        # expand the audit panel just to understand why the agent is busy.
        if any(word in text.lower() for word in ("sprawdzam", "połączono", "przygotowuję", "używa narzędzia", "przypominam", "pomocnik")):
            self.chat.append_progress(text)

    def _agent_tool_event(self, text: str) -> None:
        self.log(text)
        self.chat.append_activity(text)
        self.chat.append_progress(text)

    def _handle_approval(self, request: ApprovalRequest) -> None:
        # File writes never request a diff dialog in 0.7; this approval gate is
        # reserved for explicit process/device commands with their own consent.
        answer = QMessageBox.question(
            self, request.title, request.details,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        approved = answer == QMessageBox.StandardButton.Yes
        request.resolve(approved)
        message = f"Decyzja użytkownika: {'ZATWIERDZONO' if request.approved else 'ODRZUCONO'} · {request.title}"
        self.log(message)
        self.chat.append_activity(message)

    def _agent_completed(self, answer: str, task_id: str, prompt: str, helper: bool) -> None:
        self.chat.finish_stream()
        checkpoint_status = "completed"
        completed_files: list[str] = []
        next_step = "Nie potrzebuję teraz decyzji. Bieżący zakres jest zapisany; możesz przejrzeć zmienione pliki. Aby przejść do następnego niewykonanego etapu roadmapy, kliknij Koduj bez tekstu. Uruchomienie programu lub testów wymaga osobnego polecenia i potwierdzenia."
        if not helper:
            try:
                checkpoint_file = self.project.memory_dir / "ACTIVE_TASK.json"
                if checkpoint_file.is_file():
                    checkpoint = json.loads(checkpoint_file.read_text(encoding="utf-8"))
                    completed_files = [str(item) for item in checkpoint.get("files_written", [])][-8:]
                    next_step = str(checkpoint.get("next_step", "")).strip() or next_step
                    checkpoint_status = str(checkpoint.get("status", "completed")).casefold()
            except (OSError, ValueError, TypeError, AttributeError):
                pass
            if checkpoint_status == "paused":
                next_step = (
                    "Zadanie zostało wstrzymane z zachowanym checkpointem. Kliknij Koduj bez tekstu, "
                    "aby kontynuować od kolejnego niewykonanego kroku."
                )
            what = (
                "zakończyłem bieżący etap; zapisane pliki: " + ", ".join(completed_files)
                if completed_files else "zakończyłem bieżący etap i zapisałem checkpoint oraz dziennik działań"
            )
            self.chat.append_progress(f"CO ZROBIŁEM: {what}.\nNASTĘPNY ETAP: {next_step}")

        if not helper and checkpoint_status == "paused":
            self.chat.append_paused_message(
                task_id,
                "Kontekst lub limit kroków wymagał podziału pracy. Zachowano pierwotny cel, wykonane działania "
                "i listę plików. Nie zaczynaj od nowa — użyj przycisku Koduj bez dodatkowego tekstu.",
            )
            activity_status = "paused"
            status_text = "Agent wstrzymał etap; można kontynuować"
        else:
            self.chat.append_completion_message(
                task_id, "Wynik zapisano w pamięci projektu. Sprawdź listę zmienionych plików w dzienniku działań."
            )
            activity_status = "completed"
            status_text = "Agent zakończył zadanie"

        self.chat.append_activity(
            "Agent wstrzymał zadanie i zapisał checkpoint."
            if activity_status == "paused" else "Agent zakończył zadanie i zapisał wynik."
        )
        self._save_activity_log(task_id, prompt, "helper_chat" if helper else "agent_task", activity_status)
        target_history = self.helper_history if helper else self.chat_history
        target_history.append({"role": "user", "content": prompt})
        target_history.append({"role": "assistant", "content": answer})
        target_history[:] = target_history[-24:]
        if helper:
            self._save_helper_history()
        else:
            self._save_chat_history()
        self._set_agent_busy(False)
        self.status_label.setText(status_text)
        self.log(status_text + ".")
        self.refresh_tree()

    def _agent_failed(self, error: str) -> None:
        self.chat.finish_stream()
        self.chat.append_system(f"Błąd agenta: {error}", "#F08A8A")
        recovery = ""
        try:
            checkpoint_file = self.project.memory_dir / "ACTIVE_TASK.json"
            if checkpoint_file.is_file():
                checkpoint = json.loads(checkpoint_file.read_text(encoding="utf-8"))
                if str(checkpoint.get("status", "")).casefold() in {"interrupted", "paused", "context_compacted"}:
                    recovery = (
                        "\n\nPostęp zapisano w `.agent/ACTIVE_TASK.json`. Nie zaczynaj od nowa — "
                        "kliknij Koduj bez wpisywania tekstu, aby wznowić od kolejnego niewykonanego kroku."
                    )
        except (OSError, ValueError, TypeError, AttributeError):
            pass
        if recovery:
            self.chat.append_progress("CO ZROBIŁEM: zapisałem stan zadania przed przerwaniem.\nNASTĘPNY ETAP: " + recovery.strip())
        self.chat.append_activity("Zadanie zakończone błędem: " + error)
        self._save_activity_log(self._current_activity_id or time.strftime("%Y%m%d_%H%M%S"), "", "agent_task", "failed")
        self._set_agent_busy(False)
        self.status_label.setText("Agent zakończył pracę z błędem")
        self.log(f"Błąd agenta: {error}")

    def cancel_agent(self) -> None:
        cancelled = False
        if self.agent_worker and self.agent_worker.isRunning():
            self.agent_worker.cancel()
            cancelled = True
        if self.brainstorm_worker and self.brainstorm_worker.isRunning():
            self.brainstorm_worker.cancel()
            cancelled = True
        if self.auditor_worker and self.auditor_worker.isRunning():
            self.auditor_worker.cancel()
            cancelled = True
        if cancelled:
            self.status_label.setText("Wysłano żądanie anulowania agenta…")
            self.log("Użytkownik poprosił o anulowanie agenta.")
            self.chat.append_activity("Użytkownik zażądał anulowania zadania.")

    def run_active_file(self) -> None:
        if not self._require_project():
            return
        editor = self.active_editor()
        if not editor or not editor.path:
            QMessageBox.information(self, "Brak pliku", "Otwórz plik, który chcesz uruchomić.")
            return
        if editor.document().isModified():
            editor.save_file()
        if editor.path.suffix.lower() in {".html", ".htm"}:
            self.preview.show_file(editor.path)
            self.preview.tabs.setCurrentIndex(0)
            return
        if self.command_worker and self.command_worker.isRunning():
            QMessageBox.information(self, "Proces działa", "Zatrzymaj poprzedni proces przed uruchomieniem kolejnego.")
            return
        try:
            python_exe = sys.executable
            if editor.path.suffix.lower() == ".py":
                project_venv = self.project.require_root() / ".venv" / "Scripts" / "python.exe"
                alternate_venv = self.project.require_root() / "venv" / "Scripts" / "python.exe"
                if project_venv.exists():
                    python_exe = str(project_venv)
                elif alternate_venv.exists():
                    python_exe = str(alternate_venv)
                command = [python_exe, str(editor.path)]
            else:
                command = self._command_for_file(editor.path)
            self.preview.append_console(f"\n$ Uruchamiam {editor.path.name}")
            self.command_worker = CommandWorker(self.runner, command, self.project.require_root())
            self._start_command_worker(self.command_worker)
        except Exception as exc:
            QMessageBox.warning(self, "Nie można uruchomić pliku", str(exc))

    def run_project_tests(self) -> None:
        if not self._require_project():
            return
        if self.command_worker and self.command_worker.isRunning():
            QMessageBox.information(self, "Proces działa", "Zatrzymaj poprzedni proces przed uruchomieniem testów.")
            return
        root = self.project.require_root()
        python_exe = sys.executable
        project_venv = root / ".venv" / "Scripts" / "python.exe"
        alternate_venv = root / "venv" / "Scripts" / "python.exe"
        if project_venv.exists():
            python_exe = str(project_venv)
        elif alternate_venv.exists():
            python_exe = str(alternate_venv)
        try:
            import importlib.util
            project_pytest = root / ".venv" / "Scripts" / "pytest.exe"
            if not project_pytest.exists():
                project_pytest = root / "venv" / "Scripts" / "pytest.exe"
            has_pytest = project_pytest.exists() if python_exe != sys.executable else importlib.util.find_spec("pytest") is not None
            if has_pytest:
                command = [python_exe, "-m", "pytest", "-q"]
                test_label = "pytest"
            else:
                command = [python_exe, "-m", "unittest", "discover", "-v"]
                test_label = "unittest discover (pytest nie jest zainstalowany w środowisku projektu)"
            self.preview.append_console(f"\n$ Uruchamiam testy ({test_label})")
            self.command_worker = CommandWorker(self.runner, command, root)
            self._start_command_worker(self.command_worker)
            self.log(f"Uruchomiono testy projektu: {test_label}.")
        except Exception as exc:
            QMessageBox.warning(self, "Nie można uruchomić testów", str(exc))

    def _command_for_file(self, path: Path) -> list[str]:
        suffix = path.suffix.lower()
        if suffix in {".bat", ".cmd"}:
            return [os.environ.get("COMSPEC", "cmd.exe"), "/c", str(path)]
        if suffix == ".ps1":
            return ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(path)]
        if suffix == ".exe":
            return [str(path)]
        raise ValueError(f"Nieobsługiwany typ pliku: {suffix}")

    def run_user_command(self, command: str) -> None:
        if not self._require_project() or not command:
            return
        if self.command_worker and self.command_worker.isRunning():
            QMessageBox.information(self, "Proces działa", "Zatrzymaj poprzedni proces przed uruchomieniem kolejnego.")
            return
        self.preview.append_console(f"\n$ {command}")
        self.command_worker = CommandWorker(self.runner, command, self.project.require_root(), shell=True)
        self._start_command_worker(self.command_worker)

    def choose_and_run_exe(self) -> None:
        """Let the user launch a Windows executable in the right-hand run panel."""
        path, _ = QFileDialog.getOpenFileName(
            self, "Uruchom aplikację EXE", str(self.project.root or Path.home()), "Programy Windows (*.exe)"
        )
        if not path:
            return
        if self.command_worker and self.command_worker.isRunning():
            QMessageBox.information(self, "Proces działa", "Zatrzymaj poprzedni proces przed uruchomieniem kolejnego.")
            return
        exe_path = Path(path).resolve()
        self.preview.append_console(f"\n$ Uruchamiam EXE: {exe_path}")
        self.preview.tabs.setCurrentIndex(1)
        self.command_worker = CommandWorker(self.runner, [str(exe_path)], exe_path.parent, shell=False)
        self._start_command_worker(self.command_worker)
        self.log(f"Użytkownik uruchomił EXE: {exe_path}")

    def send_console_to_agent(self) -> None:
        output = self.preview.console.toPlainText().strip()
        if not output:
            QMessageBox.information(self, "Brak logów", "Konsola jest pusta — najpierw uruchom program lub testy.")
            return
        if self._any_agent_running():
            QMessageBox.information(self, "Agent pracuje", "Poczekaj na zakończenie aktualnego zadania.")
            return
        excerpt = output[-18000:]
        prompt = "Przeanalizuj wynik ostatniego uruchomienia. Wskaż błąd, jego prawdopodobną przyczynę i pliki, których dotyczy. Nie zmieniaj kodu ani nie uruchamiaj niczego — najpierw przedstaw diagnozę."
        self.chat.chat_tabs.setCurrentIndex(0)
        self.chat.append_user(prompt, ["run_console.txt"])
        self.chat_history.append({"role": "user", "content": "WYJŚCIE KONSOLI Z OSTATNIEGO URUCHOMIENIA:\n" + excerpt[-12000:]})
        self.start_agent(prompt, [("run_console.txt", excerpt)], helper=False)

    def _start_command_worker(self, worker: CommandWorker) -> None:
        worker.output.connect(self.preview.append_console)
        worker.completed.connect(lambda code, command: self._command_completed(code, command))
        worker.failed.connect(lambda message: self.preview.append_console(f"BŁĄD: {message}"))
        worker.start()

    def _command_completed(self, code: int, command: str) -> None:
        self.preview.append_console(f"\n[Proces zakończony: kod {code}]")
        self.log(f"Proces zakończony kodem {code}: {command}")

    def stop_process(self) -> None:
        self.runner.stop()
        self.preview.append_console("\n[Wysłano żądanie zatrzymania procesu]")

    def refresh_devices(self) -> None:
        if self.device_scan_worker and self.device_scan_worker.isRunning():
            return
        worker = DeviceScanWorker()
        self.device_scan_worker = worker
        worker.inventory_ready.connect(self._device_inventory_ready)
        worker.failed.connect(lambda message: self.log(f"Skanowanie urządzeń: {message}"))
        worker.start()

    def _device_inventory_ready(self, inventory: dict) -> None:
        self.preview.set_device_inventory(inventory)
        current_ids = device_inventory_ids(inventory)
        previous_ids = self._known_device_ids
        newly_connected = current_ids if previous_ids is None else current_ids - previous_ids
        self._known_device_ids = current_ids
        if not newly_connected:
            return

        descriptions: list[str] = []
        for item in inventory.get("android", []):
            if "android:" + str(item.get("serial", "")) in newly_connected:
                descriptions.append(
                    f"Android: {item.get('serial')} · stan: {item.get('state')}"
                )
        for item in inventory.get("serial", []):
            if "serial:" + str(item.get("device", "")) in newly_connected:
                descriptions.append(
                    f"Port {item.get('device')}: {item.get('description', 'urządzenie szeregowe')}"
                )
        for item in inventory.get("ios", []):
            if "ios:" + str(item) in newly_connected:
                descriptions.append(f"iPhone/iPad: {item}")
        for item in inventory.get("fastboot", []):
            if "fastboot:" + str(item.get("serial", "")) in newly_connected:
                descriptions.append(f"Android Fastboot: {item.get('serial')}")
        for category, label, prefix in (("usb", "Windows USB", "usb:"), ("bluetooth", "Bluetooth", "bluetooth:")):
            for line in inventory.get(category, []):
                text = str(line).strip()
                if text.casefold().startswith("instance id:"):
                    instance_id = text.split(":", 1)[1].strip()
                    if prefix + instance_id in newly_connected:
                        descriptions.append(f"{label}: {instance_id}")
        if descriptions:
            message = (
                "Wykryto nowe urządzenie:\n" + "\n".join(descriptions) + "\n\n"
                "Co chcesz z nim zrobić? Możesz wybrać operację w zakładce Urządzenia "
                "albo napisać w czacie, czy mam odczytać informacje/logi, skompilować program "
                "lub przygotować wgranie firmware. Operacje zapisujące/wgrywające wymagają potwierdzenia."
            )
            self.chat.append_system(message, "#8FCFC3")
            self.chat.append_activity("Wykryto nowe urządzenie: " + ", ".join(descriptions))
            self.status_label.setText("Wykryto nowe urządzenie — wybierz dalszą czynność w panelu Urządzenia lub czacie.")
            self.log("Nowe urządzenie: " + "; ".join(descriptions))

    def _handle_device_action(self, action: str, values: dict) -> None:
        """Run explicit device operations only after a clear user action and confirmation."""
        try:
            command: list[str] | None = None
            label = action
            if action == "android_info":
                serial = str(values.get("serial", ""))
                command = adb_command(serial, "shell", "getprop")
                label = f"Odczyt informacji Android: {serial}"
            elif action == "android_logcat":
                serial = str(values.get("serial", ""))
                command = adb_command(serial, "logcat", "-d", "-t", "1200")
                label = f"Odczyt logcat: {serial}"
            elif action == "android_install":
                serial = str(values.get("serial", ""))
                apk, _ = QFileDialog.getOpenFileName(self, "Wybierz APK", str(self.project.root or Path.home()), "Android APK (*.apk)")
                if not apk:
                    return
                command = adb_command(serial, "install", "-r", apk)
                label = f"Instalacja APK na {serial}"
            elif action == "android_push":
                serial = str(values.get("serial", ""))
                local_path, _ = QFileDialog.getOpenFileName(self, "Wybierz plik do wysłania", str(self.project.root or Path.home()), "Wszystkie pliki (*.*)")
                if not local_path:
                    return
                remote, ok = QInputDialog.getText(self, "Ścieżka w telefonie", "Ścieżka docelowa:", text="/sdcard/Download/" + Path(local_path).name)
                if not ok or not remote.strip() or not remote.startswith("/"):
                    return
                command = adb_command(serial, "push", local_path, remote.strip())
                label = f"Wysłanie pliku na {serial}"
            elif action == "ssh_test":
                command = ssh_command(str(values.get("host", "")), str(values.get("user", "")), int(values.get("port", 22)), "echo LOCAL_CODE_STUDIO_SSH_OK && uname -a")
                label = "Test połączenia SSH"
            elif action == "ssh_command":
                remote_command = str(values.get("command", "")).strip()
                if not remote_command:
                    return
                command = ssh_command(str(values.get("host", "")), str(values.get("user", "")), int(values.get("port", 22)), remote_command)
                label = "Polecenie na urządzeniu przez SSH"
            elif action == "arduino_board_list":
                import shutil
                cli = shutil.which("arduino-cli")
                if not cli:
                    raise RuntimeError("Nie znaleziono arduino-cli. Zainstaluj Arduino CLI.")
                command = [cli, "board", "list"]
                label = "Wykrywanie płytek Arduino/ESP32"
            elif action in {"ios_list", "fastboot_list", "docker_ps", "wsl_list", "usb_list", "bluetooth_list", "kubectl_nodes"}:
                import shutil
                commands = {
                    "ios_list": ("idevice_id", ["-l"], "Wykrywanie iPhone/iPad przez USB"),
                    "fastboot_list": ("fastboot", ["devices", "-l"], "Wykrywanie Android w trybie bootloader"),
                    "docker_ps": ("docker", ["ps", "-a"], "Lista kontenerów Docker"),
                    "wsl_list": ("wsl", ["-l", "-v"], "Lista dystrybucji WSL"),
                    "usb_list": ("pnputil", ["/enum-devices", "/connected", "/class", "USB"], "Lista urządzeń USB Windows"),
                    "bluetooth_list": ("pnputil", ["/enum-devices", "/connected", "/class", "Bluetooth"], "Lista urządzeń Bluetooth Windows"),
                    "kubectl_nodes": ("kubectl", ["get", "nodes", "-o", "wide"], "Lista węzłów Kubernetes"),
                }
                executable, args, label = commands[action]
                resolved = shutil.which(executable)
                if not resolved:
                    raise RuntimeError(f"Nie znaleziono narzędzia {executable} w PATH.")
                command = [resolved, *args]
            elif action in {"arduino_compile", "arduino_upload"}:
                if not self._require_project():
                    return
                sketch = str(values.get("sketch", "")).strip()
                if not sketch:
                    sketch = str(self.project.root)
                else:
                    pth = Path(sketch)
                    if not pth.is_absolute():
                        pth = self.project.safe_path(sketch)
                    sketch = str(pth.resolve())
                fqbn = str(values.get("fqbn", "")).strip()
                port = str(values.get("port", "")).strip()
                if action == "arduino_compile":
                    command = arduino_compile_command(fqbn, sketch)
                    label = f"Kompilacja szkicu dla {fqbn}"
                else:
                    command = arduino_upload_command(fqbn, port, sketch, verify=True)
                    label = f"Wgrywanie firmware na {port} ({fqbn})"
            else:
                raise ValueError(f"Nieznana operacja urządzenia: {action}")

            if not command:
                return
            needs_confirmation = action in {"android_install", "android_push", "ssh_command", "arduino_upload"}
            if needs_confirmation:
                details = f"Operacja: {label}\n\nPolecenie:\n{' '.join(command)}\n\nCzy kontynuować?"
                answer = QMessageBox.question(
                    self, "Potwierdź operację na urządzeniu", details,
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if answer != QMessageBox.StandardButton.Yes:
                    self.preview.append_console("\n[Operacja urządzenia anulowana przez użytkownika]")
                    return
            if self.command_worker and self.command_worker.isRunning():
                QMessageBox.information(self, "Proces działa", "Zatrzymaj poprzedni proces przed uruchomieniem operacji urządzenia.")
                return
            self.preview.append_console(f"\n[URZĄDZENIE] {label}\n$ {' '.join(command)}")
            worker = CommandWorker(self.runner, command, self.project.root or Path.cwd(), shell=False)
            self.command_worker = worker
            self._start_command_worker(worker)
            self.preview.tabs.setCurrentIndex(1)
            self.log(f"Uruchomiono operację urządzenia: {label}")
        except Exception as exc:
            QMessageBox.warning(self, "Nie można wykonać operacji urządzenia", str(exc))

    def open_settings(self) -> None:
        installed: list[str] = []
        try:
            installed = self.client.list_models()
        except Exception:
            pass
        dialog = SettingsDialog(self.settings, installed, self)
        if dialog.exec():
            self.settings.update(dialog.result_settings())
            self._save_settings()
            self.client = OllamaClient(self.settings["ollama_url"])
            self.model_status.setText(f"Model: {self.settings['main_model']}")
            self.log("Zapisano ustawienia agenta i modeli.")
            self.refresh_models()

    def refresh_models(self) -> None:
        try:
            models = self.client.list_models()
            self.chat.set_brainstorm_models(
                models, self.settings["main_model"], self.settings["helper_model"],
                self.settings.get("brainstorm_models"), self.settings.get("brainstorm_moderator_model"),
            )
            self.chat.set_auditor_models(models, self.settings.get("auditor_model", self.settings["main_model"]))
            self.log("Ollama: dostępne modele: " + (", ".join(models) if models else "brak pobranych modeli"))
            if self.settings["main_model"] not in models:
                self.status_label.setText(f"Brak modelu {self.settings['main_model']} – pobierz go z ustawień.")
        except Exception as exc:
            self.log(f"Ollama niedostępna: {exc}")
            self.status_label.setText("Ollama niedostępna – uruchom usługę Ollama.")

    def release_memory(self) -> None:
        if self.resource_worker and self.resource_worker.isRunning():
            return
        self.release_button.setEnabled(False)
        self.status_label.setText("Zwalnianie pamięci i rozładowywanie modeli…")
        self.resource_worker = ResourceWorker(self.settings["ollama_url"])
        self.resource_worker.finished_result.connect(self._memory_released)
        self.resource_worker.start()

    def _memory_released(self, count: int, names: list) -> None:
        self.release_button.setEnabled(True)
        if names:
            self.log("Rozładowano modele Ollama: " + ", ".join(names))
        self.log(f"Zwolnienie pamięci zakończone. Modele rozładowane: {count}; wykonano garbage collection aplikacji.")
        self.status_label.setText("Zwolniono modele Ollama; pamięć systemu jest zarządzana przez Windows.")
        self._update_resources()

    def _update_resources(self) -> None:
        try:
            snap = get_snapshot()
            gpu = f"GPU: {snap.gpu_used_gb:.1f}/{snap.gpu_total_gb:.1f} GB" if snap.gpu_used_gb is not None else "GPU: n/d"
            self.resource_label.setText(f"CPU: {snap.cpu_percent:.0f}% · RAM: {snap.ram_used_gb:.1f}/{snap.ram_total_gb:.1f} GB ({snap.ram_percent:.0f}%) · {gpu}")
        except Exception:
            pass

    @staticmethod
    def _format_tokens(value: int) -> str:
        return f"{value:,}".replace(",", " ")

    def _update_token_label(self) -> None:
        try:
            global_stats = self.token_usage.global_totals()
            project_stats = self.token_usage.project_totals(self.project.root)
            global_total = self._format_tokens(global_stats["total"])
            project_total = self._format_tokens(project_stats["total"])
            self.token_label.setText(f"TOK: studio {global_total} · projekt {project_total}")
            self.token_label.setToolTip(
                "Tokeny raportowane przez Ollama\n"
                f"Globalnie: wejście {self._format_tokens(global_stats['prompt'])} · wyjście {self._format_tokens(global_stats['completion'])} · wywołania {global_stats['requests']}\n"
                f"Ten projekt: wejście {self._format_tokens(project_stats['prompt'])} · wyjście {self._format_tokens(project_stats['completion'])} · wywołania {project_stats['requests']}"
            )
        except Exception as exc:
            self.token_label.setText("TOK: błąd odczytu")
            self.token_label.setToolTip(str(exc))

    def _record_token_usage(self, prompt_tokens: int, completion_tokens: int, model: str) -> None:
        try:
            self.token_usage.record(self.project.root, model, prompt_tokens, completion_tokens)
            self._update_token_label()
        except Exception as exc:
            self.log(f"Nie udało się zapisać statystyk tokenów: {exc}")

    def closeEvent(self, event) -> None:
        active = [editor for editor in self.editor_by_path.values() if editor.document().isModified()]
        if active:
            answer = QMessageBox.question(self, "Niezapisane zmiany", "Masz niezapisane pliki. Zapisać je przed zamknięciem?", QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No | QMessageBox.StandardButton.Cancel)
            if answer == QMessageBox.StandardButton.Cancel:
                event.ignore()
                return
            if answer == QMessageBox.StandardButton.Yes:
                self.save_project()
        if self.agent_worker and self.agent_worker.isRunning():
            self.agent_worker.cancel()
        if self.brainstorm_worker and self.brainstorm_worker.isRunning():
            self.brainstorm_worker.cancel()
        if self.auditor_worker and self.auditor_worker.isRunning():
            self.auditor_worker.cancel()
        self.runner.stop()
        self._capture_layout()
        self._save_settings()
        event.accept()


def shutil_which(name: str) -> str | None:
    import shutil
    return shutil.which(name)
