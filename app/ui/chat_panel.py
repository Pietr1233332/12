from __future__ import annotations

import html
import time
from pathlib import Path

from PySide6.QtCore import Signal, Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QGridLayout, QLabel, QPlainTextEdit, QPushButton, QProgressBar,
    QTextBrowser, QToolButton, QVBoxLayout, QWidget, QTabWidget, QGroupBox,
)


class ChatInput(QPlainTextEdit):
    """Enter sends; Shift+Enter inserts a newline."""

    send_requested = Signal()

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                super().keyPressEvent(event)
                return
            self.send_requested.emit()
            return
        super().keyPressEvent(event)


class ChatPanel(QWidget):
    send_requested = Signal(str, list)
    code_requested = Signal(str, list)
    attach_requested = Signal()
    clear_requested = Signal()
    cancel_requested = Signal()
    helper_requested = Signal(str, list)
    brainstorm_requested = Signal(str, list, int, list, str, int)
    brainstorm_clear_requested = Signal()
    models_refresh_requested = Signal()
    auditor_send_requested = Signal(str, str, list)
    auditor_clear_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(5)

        self.chat_tabs = QTabWidget()
        self.chat_tabs.setDocumentMode(True)
        self.chat_tabs.setMovable(False)
        layout.addWidget(self.chat_tabs, 1)

        # Main agent chat.
        agent_page = QWidget()
        agent_layout = QVBoxLayout(agent_page)
        agent_layout.setContentsMargins(0, 0, 0, 0)
        agent_layout.setSpacing(5)
        header = QHBoxLayout()
        self.title = QLabel("CZAT AGENTA")
        self.title.setStyleSheet("font-weight:700; color:#75D6C9; letter-spacing:1px;")
        header.addWidget(self.title)
        header.addStretch(1)
        self.activity_toggle = QToolButton()
        self.activity_toggle.setText("▸ Co robił agent? (0)")
        self.activity_toggle.setCheckable(True)
        self.activity_toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.activity_toggle.setToolTip("Rozwiń przebieg zadania: statusy, narzędzia, pliki i wyniki. To dziennik działań, nie ukryty tok myślenia modelu.")
        self.activity_toggle.toggled.connect(self._toggle_activity)
        header.addWidget(self.activity_toggle)
        self.context_label = QLabel("Kontekst: —")
        self.context_label.setStyleSheet("color:#A9BBC5; font-size:10px;")
        self.context_label.setToolTip("Wykorzystanie okna kontekstu w ostatnim wywołaniu modelu. Wartość pochodzi z prompt_eval_count zwróconego przez Ollama.")
        header.addWidget(self.context_label)
        self.context_progress = QProgressBar()
        self.context_progress.setRange(0, 100)
        self.context_progress.setValue(0)
        self.context_progress.setTextVisible(False)
        self.context_progress.setFixedWidth(92)
        self.context_progress.setFixedHeight(10)
        self.context_progress.setToolTip(self.context_label.toolTip())
        self.context_progress.setStyleSheet("QProgressBar { background:#1B2A35; border:1px solid #334A58; border-radius:4px; } QProgressBar::chunk { background:#58B7A7; border-radius:3px; }")
        header.addWidget(self.context_progress)
        self.clear_button = QPushButton("Wyczyść czat")
        self.clear_button.clicked.connect(self.clear_requested.emit)
        header.addWidget(self.clear_button)
        agent_layout.addLayout(header)

        self.activity_frame = QFrame()
        self.activity_frame.setObjectName("activityFrame")
        activity_layout = QVBoxLayout(self.activity_frame)
        activity_layout.setContentsMargins(6, 5, 6, 5)
        activity_layout.setSpacing(3)
        activity_title = QLabel("PRZEBIEG DZIAŁAŃ · plan, narzędzia, pliki, wyniki")
        activity_title.setStyleSheet("color:#8FCFC3; font-size:10px; font-weight:700;")
        activity_layout.addWidget(activity_title)
        self.activity_text = QPlainTextEdit()
        self.activity_text.setReadOnly(True)
        self.activity_text.setMaximumHeight(145)
        self.activity_text.setPlaceholderText("Po rozpoczęciu zadania pojawi się tu zapis jego przebiegu.")
        self.activity_text.setStyleSheet("QPlainTextEdit { background:#101A24; color:#C5D3DB; border:1px solid #2A414D; border-radius:4px; padding:5px; font-family:Consolas; font-size:8pt; }")
        activity_layout.addWidget(self.activity_text)
        self.activity_frame.hide()
        agent_layout.addWidget(self.activity_frame)
        self.activity_entries: list[dict[str, str]] = []

        self.transcript = QTextBrowser()
        self.transcript.setOpenExternalLinks(True)
        self.transcript.setStyleSheet("QTextBrowser { background:#0F1A24; color:#DCE5EC; border:1px solid #2A414D; border-radius:6px; padding:8px; font-family:'Segoe UI'; font-size:11.5pt; }")
        self.transcript.append(
            "<b>Local Code Studio</b><br>Najpierw omów zadanie przyciskiem „Wyślij”. "
            "Agent analizuje pomysł i może pomóc zaplanować etapy. Dopiero przycisk „Koduj” uruchamia edycję plików. "
            "Uruchamianie programu wymaga osobnego polecenia i potwierdzenia."
        )
        agent_layout.addWidget(self.transcript, 1)

        self.attachments_label = QLabel("Brak załączników")
        self.attachments_label.setStyleSheet("color:#9EB8C1; font-size:11px;")
        agent_layout.addWidget(self.attachments_label)
        self.input = ChatInput()
        self.input.setPlaceholderText("Napisz wiadomość… (Enter wysyła, Shift+Enter = nowa linia)")
        self.input.setMaximumHeight(105)
        self.input.setStyleSheet("QPlainTextEdit { background:#14232E; color:#E6EAF0; border:1px solid #34505D; border-radius:6px; padding:7px; font-size:11.5pt; }")
        self.input.send_requested.connect(self._send)
        agent_layout.addWidget(self.input)

        controls = QVBoxLayout()
        controls.setSpacing(3)
        controls_top = QHBoxLayout()
        controls_top.setSpacing(4)
        self.attach_button = QPushButton("＋ Pliki / analiza zewnętrzna")
        self.attach_button.setProperty("compact", True)
        self.attach_button.setToolTip("Dołącz pliki z projektu lub dowolnego folderu komputera. Obsługiwane są m.in. kod, TXT, PDF, DOCX i obrazy.")
        self.attach_button.clicked.connect(self.attach_requested.emit)
        controls_top.addWidget(self.attach_button)
        self.mode_hint = QLabel("Rozmowa: bez zmian w plikach · użyj „Koduj”, aby rozpocząć implementację")
        self.mode_hint.setStyleSheet("color:#A9BBC5; font-size:10px;")
        controls_top.addWidget(self.mode_hint, 1)
        self.helper_enabled = QPushButton("Pomocnik: OFF")
        self.helper_enabled.setCheckable(True)
        self.helper_enabled.setChecked(False)
        self.helper_enabled.setProperty("compact", True)
        self.helper_enabled.toggled.connect(
            lambda enabled: self.helper_enabled.setText("Pomocnik: ON" if enabled else "Pomocnik: OFF")
        )
        self.helper_enabled.setToolTip("Włącz, aby główny agent i pomocnik omówili kolejne pytanie między sobą. Wypowiedzi obu modeli pojawią się w tym czacie; dyskusja nie zmienia plików. Wyłącz, aby wrócić do rozmowy z jednym agentem.")
        controls_top.addWidget(self.helper_enabled)
        self.allow_run = QPushButton("Uruchamianie: ON")
        self.allow_run.setCheckable(True)
        self.allow_run.setChecked(True)
        self.allow_run.setProperty("compact", True)
        self.allow_run.toggled.connect(lambda enabled: self.allow_run.setText("Uruchamianie: ON" if enabled else "Uruchamianie: OFF"))
        self.allow_run.setToolTip("ON pozwala agentowi wykonać polecenie, ale dopiero gdy w bieżącej wiadomości wyraźnie napiszesz np. 'Uruchom aplikację' lub 'Uruchom testy'. Każda komenda nadal wymaga osobnego potwierdzenia. OFF całkowicie blokuje wykonywanie poleceń przez agenta.")
        controls_top.addWidget(self.allow_run)
        controls.addLayout(controls_top)

        controls_bottom = QHBoxLayout()
        controls_bottom.setSpacing(4)
        self.access_label = QLabel("Pliki projektu: dostęp ON")
        self.access_label.setToolTip("Agent może stale czytać i edytować pliki otwartego projektu. Każda edycja otrzymuje automatyczną kopię poprzedniej wersji.")
        self.access_label.setStyleSheet("color:#8FCFC3; font-size:10px;")
        controls_bottom.addWidget(self.access_label)
        controls_bottom.addStretch(1)
        self.helper_button = QPushButton("Czat pomocnika")
        self.helper_button.setProperty("compact", True)
        self.helper_button.setToolTip("Otwiera osobny, tylko do odczytu wątek z modelem pomocniczym.")
        self.helper_button.clicked.connect(self._send_helper)
        controls_bottom.addWidget(self.helper_button)
        self.cancel_button = QPushButton("Anuluj")
        self.cancel_button.setProperty("compact", True)
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self.cancel_requested.emit)
        controls_bottom.addWidget(self.cancel_button)
        self.send_button = QPushButton("Wyślij  ➤")
        self.send_button.setObjectName("primaryButton")
        self.send_button.setProperty("compact", True)
        self.send_button.clicked.connect(self._send)
        controls_bottom.addWidget(self.send_button)
        self.code_button = QPushButton("Koduj  ⚒")
        self.code_button.setObjectName("primaryButton")
        self.code_button.setProperty("compact", True)
        self.code_button.setToolTip("Rozpocznij implementację dopiero po wcześniejszym omówieniu zadania. Agent wykorzysta dotychczasową rozmowę jako kontekst.")
        self.code_button.clicked.connect(self._code)
        controls_bottom.addWidget(self.code_button)
        controls.addLayout(controls_bottom)
        agent_layout.addLayout(controls)
        self.chat_tabs.addTab(agent_page, "Agent")

        # Dedicated project brainstorm room. It shares the active project's memory/context,
        # but has its own transcript, input and persisted history.
        brainstorm_page = QWidget()
        brainstorm_layout = QVBoxLayout(brainstorm_page)
        brainstorm_layout.setContentsMargins(0, 0, 0, 0)
        brainstorm_layout.setSpacing(5)
        brainstorm_header = QHBoxLayout()
        brainstorm_title = QLabel("WARSZTAT PROJEKTOWANIA APLIKACJI")
        brainstorm_title.setStyleSheet("font-weight:700; color:#E7B86A; letter-spacing:0.7px;")
        brainstorm_header.addWidget(brainstorm_title)
        brainstorm_header.addStretch(1)
        process_hint = QLabel("3 role · sekwencyjnie · brief do implementacji")
        process_hint.setStyleSheet("color:#A9BBC5; font-size:10px;")
        brainstorm_header.addWidget(process_hint)
        self.brainstorm_refresh_button = QPushButton("⟳ Modele")
        self.brainstorm_refresh_button.setToolTip("Pobierz ponownie listę modeli z lokalnej Ollama.")
        self.brainstorm_refresh_button.clicked.connect(self.models_refresh_requested.emit)
        brainstorm_header.addWidget(self.brainstorm_refresh_button)
        self.brainstorm_clear_button = QPushButton("Wyczyść warsztat")
        self.brainstorm_clear_button.clicked.connect(self.brainstorm_clear_requested.emit)
        brainstorm_header.addWidget(self.brainstorm_clear_button)
        brainstorm_layout.addLayout(brainstorm_header)

        self.brainstorm_count = QComboBox()
        self.brainstorm_count.addItem("3", 3)
        self.brainstorm_count.setCurrentIndex(0)
        self.brainstorm_count.hide()  # compatibility with MainWindow signal signatures
        self.brainstorm_rounds = QComboBox()
        self.brainstorm_rounds.addItem("1", 1)
        self.brainstorm_rounds.hide()  # the product workshop has a fixed four-step flow

        self.brainstorm_model_group = QGroupBox("Dobierz model dla każdej roli — Agent 1 prowadzi i podejmuje decyzję końcową")
        model_grid = QGridLayout(self.brainstorm_model_group)
        model_grid.setContentsMargins(8, 6, 8, 6)
        model_grid.setHorizontalSpacing(8)
        model_grid.setVerticalSpacing(5)
        self.brainstorm_role_names = [
            "Agent 1 — Moderator / Product Owner",
            "Agent 2 — Eksplorator / Kreatywny Researcher",
            "Agent 3 — Krytyk / Feasibility & Prototyper",
        ]
        role_descriptions = [
            "Definiuje problem, użytkownika i ograniczenia; na końcu wybiera 2–3 kierunki i zapisuje brief.",
            "Generuje pomysły, persony, user journey i alternatywy — bez krytykowania na starcie.",
            "Sprawdza wykonalność, ryzyka, koszt oraz szkicuje MVP, API i UI.",
        ]
        self.brainstorm_model_selectors: list[QComboBox] = []
        self.brainstorm_model_row_widgets: list[QWidget] = []
        for idx, (role_name, description) in enumerate(zip(self.brainstorm_role_names, role_descriptions)):
            row_widget = QWidget()
            row_layout = QVBoxLayout(row_widget)
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.setSpacing(2)
            title_row = QHBoxLayout()
            role_label = QLabel(role_name)
            role_label.setStyleSheet("font-weight:600; color:#DCE5EC;")
            title_row.addWidget(role_label, 1)
            combo = QComboBox()
            combo.setEditable(False)
            combo.setMinimumWidth(210)
            combo.setToolTip(f"Model używany przez: {role_name}. Thinking jest wykrywany osobno dla tego modelu.")
            title_row.addWidget(combo)
            row_layout.addLayout(title_row)
            description_label = QLabel(description)
            description_label.setWordWrap(True)
            description_label.setStyleSheet("color:#93A8B4; font-size:10px;")
            row_layout.addWidget(description_label)
            model_grid.addWidget(row_widget, idx, 0)
            self.brainstorm_model_selectors.append(combo)
            self.brainstorm_model_row_widgets.append(row_widget)
        # Agent 1 is also the final Product Owner; keep this alias for persisted settings compatibility.
        self.brainstorm_moderator_model = self.brainstorm_model_selectors[0]
        brainstorm_layout.addWidget(self.brainstorm_model_group)
        self.brainstorm_info = QLabel(
            "Opcjonalny warsztat do opracowania pomysłu na aplikację. Wykonuje wyłącznie analizę i zapisuje trzy dokumenty: Product Brief, Technical Blueprint oraz MVP Roadmap; nie zmienia kodu. Przebieg: "
            "1) Product Owner definiuje problem, użytkownika i ograniczenia; "
            "2) Researcher generuje możliwości bez oceniania; "
            "3) Prototyper sprawdza wykonalność, ryzyka i szkicuje MVP/API/UI; "
            "4) Product Owner wybiera kierunek i zapisuje Product Brief, Technical Blueprint oraz MVP Roadmap. "
            "Warsztat nie koduje. Po zakończeniu przycisk „Przekaż plan do Agenta” wstawi polecenie do głównego czatu; "
            "implementacja ruszy dopiero po osobnym kliknięciu Koduj."
        )
        self.brainstorm_info.setWordWrap(True)
        self.brainstorm_info.setStyleSheet("color:#A9BBC5; font-size:10px;")
        brainstorm_layout.addWidget(self.brainstorm_info)
        self.brainstorm_transcript = QTextBrowser()
        self.brainstorm_transcript.setOpenExternalLinks(True)
        self.brainstorm_transcript.setStyleSheet("QTextBrowser { background:#0F1A24; color:#DCE5EC; border:1px solid #2A414D; border-radius:6px; padding:8px; font-family:'Segoe UI'; font-size:11.5pt; }")
        self.brainstorm_transcript.append("<b>Warsztat projektowania aplikacji</b><br>Opisz pomysł lub problem użytkownika. Product Owner określi problem i ograniczenia, Researcher wygeneruje możliwości, a Prototyper oceni wykonalność. Product Owner wybierze kierunek i przygotuje Product Brief, Technical Blueprint oraz MVP Roadmap. Warsztat nie koduje.")
        brainstorm_layout.addWidget(self.brainstorm_transcript, 1)
        self.brainstorm_attachments_label = QLabel("Brak załączników")
        self.brainstorm_attachments_label.setStyleSheet("color:#9EB8C1; font-size:11px;")
        brainstorm_layout.addWidget(self.brainstorm_attachments_label)
        self.brainstorm_input = ChatInput()
        self.brainstorm_input.setPlaceholderText("Opisz pomysł na aplikację lub problem użytkownika… (Enter rozpoczyna warsztat)")
        self.brainstorm_input.setMaximumHeight(105)
        self.brainstorm_input.setStyleSheet("QPlainTextEdit { background:#14232E; color:#E6EAF0; border:1px solid #7B6240; border-radius:6px; padding:7px; font-size:11.5pt; }")
        self.brainstorm_input.send_requested.connect(self._send_brainstorm)
        brainstorm_layout.addWidget(self.brainstorm_input)
        brainstorm_controls = QHBoxLayout()
        self.brainstorm_attach_button = QPushButton("＋ Pliki")
        self.brainstorm_attach_button.clicked.connect(self.attach_requested.emit)
        brainstorm_controls.addWidget(self.brainstorm_attach_button)
        brainstorm_controls.addStretch(1)
        self.brainstorm_cancel_button = QPushButton("Anuluj warsztat")
        self.brainstorm_cancel_button.setEnabled(False)
        self.brainstorm_cancel_button.clicked.connect(self.cancel_requested.emit)
        brainstorm_controls.addWidget(self.brainstorm_cancel_button)
        self.use_product_brief_button = QPushButton("Przekaż plan do Agenta →")
        self.use_product_brief_button.setToolTip("Wstawi do głównego czatu polecenie użycia Product Brief, Technical Blueprint i MVP Roadmap. Kodowanie rozpocznie się dopiero po kliknięciu Koduj.")
        self.use_product_brief_button.setVisible(False)
        self.use_product_brief_button.clicked.connect(self._prefill_agent_from_product_brief)
        brainstorm_controls.addWidget(self.use_product_brief_button)
        self.brainstorm_send_button = QPushButton("Rozpocznij warsztat  ➤")
        self.brainstorm_send_button.setObjectName("primaryButton")
        self.brainstorm_send_button.clicked.connect(self._send_brainstorm)
        brainstorm_controls.addWidget(self.brainstorm_send_button)
        brainstorm_layout.addLayout(brainstorm_controls)
        self.chat_tabs.addTab(brainstorm_page, "Burza mózgów")

        # Conversational project auditor: read-only access to source, plans and chat history.
        auditor_page = QWidget()
        auditor_layout = QVBoxLayout(auditor_page)
        auditor_layout.setContentsMargins(0, 0, 0, 0)
        auditor_layout.setSpacing(5)
        auditor_header = QHBoxLayout()
        auditor_title = QLabel("AUDYTOR PROJEKTU")
        auditor_title.setStyleSheet("font-weight:700; color:#8FB6E8; letter-spacing:0.8px;")
        auditor_header.addWidget(auditor_title)
        auditor_header.addStretch(1)
        auditor_header.addWidget(QLabel("Model:"))
        self.auditor_model_selector = QComboBox()
        self.auditor_model_selector.setMinimumWidth(190)
        self.auditor_model_selector.setToolTip("Model do niezależnego audytu projektu. Nie otrzymuje narzędzi zapisu ani uruchamiania.")
        auditor_header.addWidget(self.auditor_model_selector)
        self.auditor_refresh_button = QPushButton("⟳")
        self.auditor_refresh_button.setToolTip("Odśwież listę lokalnych modeli Ollama.")
        self.auditor_refresh_button.clicked.connect(self.models_refresh_requested.emit)
        auditor_header.addWidget(self.auditor_refresh_button)
        self.auditor_clear_button = QPushButton("Wyczyść audyt")
        self.auditor_clear_button.clicked.connect(self.auditor_clear_requested.emit)
        auditor_header.addWidget(self.auditor_clear_button)
        auditor_layout.addLayout(auditor_header)
        auditor_info = QLabel(
            "Audytor może analizować kod, dokumentację, historię rozmów i warsztatu, sprawdzać składnię oraz proponować następne kroki. "
            "Działa tylko do odczytu — nie zmienia plików i nie uruchamia programów."
        )
        auditor_info.setWordWrap(True)
        auditor_info.setStyleSheet("color:#A9BBC5; font-size:10px;")
        auditor_layout.addWidget(auditor_info)
        self.auditor_transcript = QTextBrowser()
        self.auditor_transcript.setOpenExternalLinks(True)
        self.auditor_transcript.setStyleSheet("QTextBrowser { background:#0F1A24; color:#DCE5EC; border:1px solid #2A414D; border-radius:6px; padding:8px; font-family:'Segoe UI'; font-size:11.5pt; }")
        self.auditor_transcript.append("<b>Audytor projektu</b><br>Zapytaj o aktualny etap, następne kroki, spójność plików, składnię, literówki lub zgodność implementacji z planem.")
        auditor_layout.addWidget(self.auditor_transcript, 1)
        self.auditor_attachments_label = QLabel("Brak załączników")
        self.auditor_attachments_label.setStyleSheet("color:#9EB8C1; font-size:11px;")
        auditor_layout.addWidget(self.auditor_attachments_label)
        self.auditor_input = ChatInput()
        self.auditor_input.setPlaceholderText("Zapytaj audytora o projekt, pliki lub następny etap… (Enter wysyła)")
        self.auditor_input.setMaximumHeight(105)
        self.auditor_input.setStyleSheet("QPlainTextEdit { background:#14232E; color:#E6EAF0; border:1px solid #49648B; border-radius:6px; padding:7px; font-size:11.5pt; }")
        self.auditor_input.send_requested.connect(self._send_auditor)
        auditor_layout.addWidget(self.auditor_input)
        auditor_controls = QHBoxLayout()
        self.auditor_attach_button = QPushButton("＋ Pliki")
        self.auditor_attach_button.clicked.connect(self.attach_requested.emit)
        auditor_controls.addWidget(self.auditor_attach_button)
        auditor_controls.addStretch(1)
        self.auditor_cancel_button = QPushButton("Anuluj audyt")
        self.auditor_cancel_button.setEnabled(False)
        self.auditor_cancel_button.clicked.connect(self.cancel_requested.emit)
        auditor_controls.addWidget(self.auditor_cancel_button)
        self.auditor_send_button = QPushButton("Zapytaj audytora  ➤")
        self.auditor_send_button.setObjectName("primaryButton")
        self.auditor_send_button.clicked.connect(self._send_auditor)
        auditor_controls.addWidget(self.auditor_send_button)
        auditor_layout.addLayout(auditor_controls)
        self.auditor_attachments: list[tuple[str, str]] = []
        self._auditor_stream_active = False
        self.chat_tabs.addTab(auditor_page, "Audytor")

        # Small launcher above the chat area lets the user jump straight to the separate room.
        launcher = QHBoxLayout()
        launcher.addStretch(1)
        self.open_brainstorm_button = QToolButton()
        self.open_brainstorm_button.setText("✦ Otwórz osobny czat burzy mózgów")
        self.open_brainstorm_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.open_brainstorm_button.clicked.connect(lambda: self.chat_tabs.setCurrentIndex(1))
        self.brainstorm_button = self.open_brainstorm_button  # compatibility with busy-state wiring
        launcher.addWidget(self.open_brainstorm_button)
        layout.insertLayout(0, launcher)

        self.attachments: list[tuple[str, str]] = []
        self.brainstorm_attachments: list[tuple[str, str]] = []
        self._stream_active = False
        self._brainstorm_stream_active = False
        self.auditor_attachments: list[tuple[str, str]] = getattr(self, "auditor_attachments", [])

    def set_brainstorm_models(
        self, models: list[str], main_model: str, helper_model: str,
        preferred_models: list[str] | None = None, preferred_moderator: str | None = None,
    ) -> None:
        """Refresh three Product Workshop model selectors, preserving valid choices."""
        unique_models = list(dict.fromkeys(model for model in models if model))
        if not unique_models:
            unique_models = list(dict.fromkeys([main_model, helper_model]))
        defaults = [main_model, helper_model, main_model]
        preferred = list(preferred_models or [])
        for index, combo in enumerate(self.brainstorm_model_selectors):
            current = combo.currentData() or combo.currentText()
            combo.blockSignals(True)
            combo.clear()
            combo.addItems(unique_models)
            preferred_model = preferred[index] if index < len(preferred) else ""
            desired = current if current in unique_models else (
                preferred_model if preferred_model in unique_models else
                (defaults[index] if defaults[index] in unique_models else unique_models[0])
            )
            position = combo.findText(desired)
            if position >= 0:
                combo.setCurrentIndex(position)
            combo.blockSignals(False)

    def set_auditor_models(self, models: list[str], preferred: str = "") -> None:
        unique = list(dict.fromkeys(model for model in models if model))
        current = self.auditor_model_selector.currentText()
        desired = current if current in unique else (preferred if preferred in unique else (unique[0] if unique else ""))
        self.auditor_model_selector.blockSignals(True)
        self.auditor_model_selector.clear()
        self.auditor_model_selector.addItems(unique)
        if desired:
            index = self.auditor_model_selector.findText(desired)
            if index >= 0:
                self.auditor_model_selector.setCurrentIndex(index)
        self.auditor_model_selector.blockSignals(False)

    def selected_auditor_model(self) -> str:
        return self.auditor_model_selector.currentText().strip()

    def set_brainstorm_rounds(self, rounds: int) -> None:
        # Kept for settings compatibility. Product Workshop uses one fixed four-step flow.
        self.brainstorm_rounds.setCurrentIndex(0)

    def selected_brainstorm_models(self) -> tuple[list[str], str]:
        selected = [(combo.currentData() or combo.currentText()).strip() for combo in self.brainstorm_model_selectors]
        return selected, (selected[0] if selected else "")

    def _update_brainstorm_model_visibility(self, *_args) -> None:
        for widget in self.brainstorm_model_row_widgets:
            widget.setVisible(True)

    def set_product_brief_available(self, available: bool) -> None:
        self.use_product_brief_button.setVisible(bool(available))

    def _prefill_agent_from_product_brief(self) -> None:
        instruction = (
            "Na podstawie trzech dokumentów warsztatu przygotuj i zrealizuj uzgodnione MVP: "
            ".agent/PRODUCT_BRIEF.md (cel, użytkownik i zakres), "
            ".agent/TECHNICAL_BLUEPRINT.md (architektura, moduły, biblioteki, API i dane) oraz "
            ".agent/MVP_ROADMAP.md (kolejność etapów, zadania i kryteria ukończenia). "
            "Najpierw przeczytaj wszystkie trzy dokumenty w całości oraz aktualny stan i pliki projektu. "
            "Traktuj Product Brief jako źródło zakresu, Technical Blueprint jako uzgodniony kierunek techniczny, "
            "a MVP Roadmap jako kolejność pracy. Jeśli dokumenty są niekompletne lub sprzeczne, wskaż to przed zmianami. "
            "Następnie realizuj roadmapę etapami, bez samowolnego rozszerzania zakresu MVP. "
            "Kodowanie uruchomię osobnym przyciskiem Koduj; nie uruchamiaj programu bez osobnego polecenia."
        )
        self.input.setPlainText(instruction)
        self.chat_tabs.setCurrentIndex(0)
        self.input.setFocus()

    def set_context_usage(self, prompt_tokens: int, context_limit: int, model: str = "") -> None:
        limit = max(1, int(context_limit))
        used = max(0, int(prompt_tokens))
        percent = min(100, round(used * 100 / limit))
        self.context_label.setText(f"Kontekst: {used:,}/{limit:,} · {percent}%".replace(",", " "))
        self.context_label.setToolTip(
            "Wykorzystanie okna kontekstu w ostatnim wywołaniu modelu.\n"
            f"Tokeny wejściowe: {used:,}\nLimit ustawiony: {limit:,}\n"
            + (f"Model: {model}" if model else "")
        )
        self.context_progress.setValue(percent)
        if percent >= 90:
            chunk = "#E06C75"
        elif percent >= 75:
            chunk = "#D6A85F"
        else:
            chunk = "#58B7A7"
        self.context_progress.setStyleSheet(
            "QProgressBar { background:#1B2A35; border:1px solid #334A58; border-radius:4px; } "
            f"QProgressBar::chunk {{ background:{chunk}; border-radius:3px; }}"
        )

    def append_completion_message(self, task_id: str, details: str = "") -> None:
        safe_id = html.escape(task_id or "—")
        safe_details = html.escape(details).replace("\n", "<br>")
        extra = f"<br><span style='color:#A9BBC5'>{safe_details}</span>" if details else ""
        self.transcript.append(
            "<div style='margin:10px 0; padding:9px; background:#15332F; border:1px solid #347568; border-radius:6px;'>"
            "<span style='color:#91E1C5; font-weight:700'>✓ ZADANIE ZAKOŃCZONE</span><br>"
            f"<span style='color:#CFE6DF'>Zapisano wynik: {safe_id}</span>{extra}</div>"
        )

    def append_paused_message(self, task_id: str, details: str = "") -> None:
        safe_id = html.escape(task_id or "—")
        safe_details = html.escape(details).replace("\n", "<br>")
        extra = f"<br><span style='color:#D8C59F'>{safe_details}</span>" if details else ""
        self.transcript.append(
            "<div style='margin:10px 0; padding:9px; background:#342B1C; border:1px solid #8B6E3B; border-radius:6px;'>"
            "<span style='color:#F0C879; font-weight:700'>Ⅱ ZADANIE WSTRZYMANE — POSTĘP ZAPISANY</span><br>"
            f"<span style='color:#E8DCC5'>Checkpoint: {safe_id}</span>{extra}<br>"
            "<span style='color:#F0C879'>Aby kontynuować, kliknij Koduj bez wpisywania tekstu.</span></div>"
        )

    def clear_brainstorm_requested(self) -> None:
        self.brainstorm_transcript.clear()
        self.brainstorm_transcript.append("<b>Nowa dyskusja</b><br>Wpisz nowe pytanie badawcze. Kontekst projektu pozostaje dostępny.")
        self.brainstorm_attachments.clear()
        self.brainstorm_attachments_label.setText("Brak załączników")

    def active_is_brainstorm(self) -> bool:
        return self.chat_tabs.currentIndex() == 1

    def active_is_auditor(self) -> bool:
        return self.chat_tabs.currentIndex() == 2

    def focus_brainstorm(self) -> None:
        self.chat_tabs.setCurrentIndex(1)
        self.brainstorm_input.setFocus()

    def _toggle_activity(self, checked: bool) -> None:
        self.activity_frame.setVisible(checked)
        arrow = "▾" if checked else "▸"
        self.activity_toggle.setText(f"{arrow} Co robił agent? ({len(self.activity_entries)})")

    def begin_activity(self, prompt: str, mode: str = "Agent") -> None:
        self.activity_entries = []
        self.activity_text.clear()
        self.activity_toggle.setChecked(False)
        self.append_activity(f"Rozpoczęto: {mode}")
        self.append_activity("Cel: " + (prompt.strip().replace("\n", " ")[:700] or "analiza załączników"))
        self.append_activity("Plan pracy: rozpoznanie potrzebnych informacji → analiza → użycie narzędzi/testy wyłącznie na polecenie → podsumowanie.")

    def append_activity(self, message: str) -> None:
        stamp = time.strftime("%H:%M:%S")
        entry = {"time": stamp, "message": str(message)}
        self.activity_entries.append(entry)
        self.activity_text.appendPlainText(f"[{stamp}] {message}")
        self.activity_toggle.setText(("▾" if self.activity_toggle.isChecked() else "▸") + f" Co robił agent? ({len(self.activity_entries)})")
        scrollbar = self.activity_text.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def get_activity_entries(self) -> list[dict[str, str]]:
        return list(self.activity_entries)

    def restore_activity(self, prompt: str, kind: str, entries: list[dict[str, str]]) -> None:
        self.activity_entries = []
        self.activity_text.clear()
        if prompt or kind:
            self.append_activity(f"Ostatni zapisany przebieg: {kind or 'zadanie'}")
            if prompt:
                self.append_activity("Cel: " + prompt.replace("\n", " ")[:700])
        for item in entries:
            self.append_activity(str(item.get("message", "")))
        self.activity_toggle.setChecked(False)

    def set_attachments(self, files: list[tuple[str, str]]) -> None:
        if self.active_is_auditor():
            self.auditor_attachments = files
            self.auditor_attachments_label.setText("Załączniki: " + (", ".join(Path(name).name for name, _ in files) if files else "brak"))
        elif self.active_is_brainstorm():
            self.brainstorm_attachments = files
            self.brainstorm_attachments_label.setText("Załączniki: " + (", ".join(Path(name).name for name, _ in files) if files else "brak"))
        else:
            self.attachments = files
            self.attachments_label.setText("Załączniki: " + (", ".join(Path(name).name for name, _ in files) if files else "brak"))

    def _take_message(self, brainstorm: bool = False) -> tuple[str, list[tuple[str, str]]]:
        editor = self.brainstorm_input if brainstorm else self.input
        text = editor.toPlainText().strip()
        if brainstorm:
            attachments = self.brainstorm_attachments[:]
            self.brainstorm_attachments.clear()
            self.brainstorm_attachments_label.setText("Brak załączników")
        else:
            attachments = self.attachments[:]
            self.attachments.clear()
            self.attachments_label.setText("Brak załączników")
        if text:
            editor.clear()
        return text, attachments

    def _send(self) -> None:
        text, attachments = self._take_message(False)
        if text or attachments:
            self.append_user(text, [Path(name).name for name, _ in attachments])
            self.send_requested.emit(text or "Przeanalizuj załączone pliki.", attachments)

    def _code(self) -> None:
        text, attachments = self._take_message(False)
        if text or attachments:
            self.append_user(text, [Path(name).name for name, _ in attachments])
            payload = text
        else:
            self.append_system(
                "Uruchamiam kodowanie na podstawie dotychczasowej rozmowy, planu warsztatu lub checkpointu. "
                "Nie musisz dopisywać kolejnego polecenia.", "#8FCFC3"
            )
            # Use an explicit sentinel instead of an empty Qt signal payload. MainWindow
            # resolves it from the conversation, workshop artifacts or ACTIVE_TASK.json.
            payload = "__AUTO_CONTINUE_FROM_PROJECT__"
        self.append_system("Polecenie przekazane do trybu kodowania. Agent rozpocznie modyfikację plików.", "#8FCFC3")
        self.code_requested.emit(payload, attachments)

    def _send_helper(self) -> None:
        text, attachments = self._take_message(False)
        if text or attachments:
            self.append_user(text, [Path(name).name for name, _ in attachments])
            self.helper_requested.emit(text or "Przeanalizuj załączone pliki.", attachments)

    def _send_auditor(self) -> None:
        text = self.auditor_input.toPlainText().strip()
        attachments = self.auditor_attachments[:]
        if not text and not attachments:
            text = "Wykonaj ogólny audyt projektu: oceń aktualny etap, następne kroki, składnię i literówki."
        self.auditor_input.clear()
        self.auditor_attachments.clear()
        self.auditor_attachments_label.setText("Brak załączników")
        filenames = [Path(name).name for name, _ in attachments]
        safe = html.escape(text).replace("\n", "<br>")
        extra = "<br><i>Załączniki: " + ", ".join(html.escape(name) for name in filenames) + "</i>" if filenames else ""
        self.auditor_transcript.append(f"<p style='color:#9CC5F0'><b>TY · AUDYT</b><br>{safe}{extra}</p>")
        self.auditor_send_requested.emit(self.selected_auditor_model(), text, attachments)

    def append_auditor_user(self, text: str, filenames: list[str] | None = None) -> None:
        safe = html.escape(text or "(audyt załączników)").replace("\n", "<br>")
        extra = "<br><i>Załączniki: " + ", ".join(html.escape(name) for name in (filenames or [])) + "</i>" if filenames else ""
        self.auditor_transcript.append(f"<p style='color:#9CC5F0'><b>TY · AUDYT</b><br>{safe}{extra}</p>")

    def start_auditor_message(self, model: str) -> None:
        self.auditor_transcript.append(f"<p style='color:#8FB6E8'><b>AUDYTOR · {html.escape(model)}</b></p>")
        self._auditor_stream_active = True

    def append_auditor_token(self, token: str) -> None:
        if not self._auditor_stream_active:
            self.start_auditor_message(self.selected_auditor_model() or "Ollama")
        cursor = self.auditor_transcript.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText(token)
        self.auditor_transcript.setTextCursor(cursor)
        self.auditor_transcript.ensureCursorVisible()

    def append_auditor_system(self, text: str, color: str = "#8FB6E8") -> None:
        safe = html.escape(text).replace("\n", "<br>")
        self.auditor_transcript.append(f"<p style='color:{color}; font-size:10.5pt'>▸ {safe}</p>")

    def finish_auditor_stream(self) -> None:
        if self._auditor_stream_active:
            cursor = self.auditor_transcript.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.End)
            cursor.insertBlock()
            self.auditor_transcript.setTextCursor(cursor)
            self._auditor_stream_active = False

    def clear_auditor_transcript(self) -> None:
        self._auditor_stream_active = False
        self.auditor_transcript.clear()
        self.auditor_transcript.append("<b>Nowy audyt</b><br>Zapytaj o stan projektu, kod, dokumentację lub najbliższe kroki.")
        self.auditor_attachments.clear()
        self.auditor_attachments_label.setText("Brak załączników")

    def _send_brainstorm(self) -> None:
        text, attachments = self._take_message(True)
        if text or attachments:
            self.append_brainstorm_user(text, [Path(name).name for name, _ in attachments])
            selected_models, moderator_model = self.selected_brainstorm_models()
            self.brainstorm_requested.emit(
                text or "Na podstawie załączonych plików i kontekstu projektu przygotuj Product Brief dla aplikacji.",
                attachments, 3, selected_models, moderator_model, 1,
            )

    def append_user(self, text: str, filenames: list[str] | None = None) -> None:
        safe = html.escape(text or "(bez dodatkowej wiadomości)").replace("\n", "<br>")
        safe_names = [html.escape(name) for name in (filenames or [])]
        extras = "<br><i>Załączniki: " + ", ".join(safe_names) + "</i>" if safe_names else ""
        self.transcript.append(f"<p style='color:#8FD5D2; font-size:11.5pt'><b>TY</b><br>{safe}{extras}</p>")

    def append_brainstorm_user(self, text: str, filenames: list[str] | None = None) -> None:
        safe = html.escape(text or "(bez dodatkowej wiadomości)").replace("\n", "<br>")
        safe_names = [html.escape(name) for name in (filenames or [])]
        extras = "<br><i>Załączniki: " + ", ".join(safe_names) + "</i>" if safe_names else ""
        self.brainstorm_transcript.append(f"<p style='color:#E7B86A'><b>TY · PYTANIE BADAWCZE</b><br>{safe}{extras}</p>")

    def start_assistant_message(self, model: str, helper: bool = False) -> None:
        label = "POMOCNIK" if helper else "AGENT"
        safe_model = html.escape(model)
        cursor = self.transcript.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertBlock()
        cursor.insertHtml(f"<span style='color:#75D6C9'><b>{label} · {safe_model}</b></span><br>")
        self.transcript.setTextCursor(cursor)
        self._stream_active = True

    def append_stream_token(self, token: str) -> None:
        if not self._stream_active:
            self.start_assistant_message("Ollama")
        cursor = self.transcript.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText(token)
        self.transcript.setTextCursor(cursor)
        self.transcript.ensureCursorVisible()

    def append_assistant(self, text: str) -> None:
        safe = html.escape(text).replace("\n", "<br>")
        self.transcript.append(f"<div style='color:#DCE5EC; font-size:11.5pt; line-height:1.35; margin-bottom:12px'>{safe}</div>")

    def append_brainstorm_turn(self, agent: str, model: str, text: str, moderator: bool = False, separate: bool = True) -> None:
        safe_agent = html.escape(agent)
        safe_model = html.escape(model)
        safe_text = html.escape(text).replace("\n", "<br>")
        color = "#E7B86A" if moderator else "#8FD5D2"
        prefix = "WSPÓLNY WNIOSEK" if moderator else "AGENT W DYSKUSJI"
        target = self.brainstorm_transcript if separate else self.transcript
        target.append(
            f"<div style='border-left:3px solid {color}; padding:5px 9px; margin:9px 0 12px 0;'>"
            f"<span style='color:{color}; font-size:11.5pt'><b>{prefix}: {safe_agent}</b></span> "
            f"<span style='color:#8499A4; font-size:10px'>· {safe_model}</span><br>"
            f"<span style='color:#DCE5EC; font-size:11.5pt'>{safe_text}</span></div>"
        )

    def finish_stream(self) -> None:
        if self._stream_active:
            cursor = self.transcript.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.End)
            cursor.insertBlock()
            self.transcript.setTextCursor(cursor)
            self._stream_active = False

    def append_system(self, text: str, color: str = "#9EB8C1") -> None:
        safe = html.escape(text).replace("\n", "<br>")
        self.transcript.append(f"<p style='color:{color}; font-size:10.5pt'>{safe}</p>")

    def append_brainstorm_system(self, text: str, color: str = "#B8A17E") -> None:
        safe = html.escape(text).replace("\n", "<br>")
        self.brainstorm_transcript.append(f"<p style='color:{color}; font-size:11px'>{safe}</p>")

    def append_progress(self, text: str) -> None:
        safe = html.escape(text).replace("\n", "<br>")
        if "CO ZROBIŁEM:" in text and "NASTĘPNY ETAP:" in text:
            safe = safe.replace("CO ZROBIŁEM:", "<b>CO ZROBIŁEM:</b>").replace("NASTĘPNY ETAP:", "<b>NASTĘPNY ETAP:</b>")
            self.transcript.append(
                f"<div style='background:#142A32; border-left:3px solid #58B7A7; color:#C8DFDE; "
                f"font-size:10.5pt; line-height:1.3; padding:6px 9px; margin:5px 0 8px 8px'>{safe}</div>"
            )
        else:
            self.transcript.append(f"<p style='color:#8EA6B2; font-size:10pt; margin:2px 0 4px 8px'>▸ {safe}</p>")

    def clear_transcript(self) -> None:
        self._stream_active = False
        self._brainstorm_stream_active = False
        self.transcript.clear()
        self.transcript.append("<b>Rozmowa wyczyszczona.</b> Możesz rozpocząć nową rozmowę w tym projekcie.")
        self.brainstorm_transcript.clear()
        self.brainstorm_transcript.append("<b>Warsztat projektowania aplikacji</b><br>Opisz pomysł lub problem użytkownika.")
        self.activity_entries = []
        self.activity_text.clear()
        self.activity_toggle.setChecked(False)
        self.activity_toggle.setText("▸ Co robił agent? (0)")
        self.attachments = []
        self.brainstorm_attachments = []
        self.auditor_attachments = []
        self.auditor_transcript.clear()
        self.auditor_transcript.append("<b>Audytor projektu</b><br>Zapytaj o aktualny stan projektu.")
        self.attachments_label.setText("Brak załączników")
        self.brainstorm_attachments_label.setText("Brak załączników")
        self.auditor_attachments_label.setText("Brak załączników")
