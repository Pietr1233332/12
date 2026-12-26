from __future__ import annotations

import subprocess

from PySide6.QtCore import QProcess
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QPushButton, QSpinBox, QTextBrowser, QVBoxLayout,
)

MODEL_INFO = {
    "qwen3.5:9b": "Główny agent. Dobry kompromis jakości i rozmiaru; kodowanie, rozumowanie, analiza obrazów i narzędzia. Zalecany na RTX 2080 Ti 11 GB po kwantyzacji Q4.",
    "qwen3.5:4b": "Lżejszy agent pomocniczy. Szybszy i mniej pamięciożerny; streszczanie logów, przegląd zmian i proste zadania. Mniejsza jakość przy trudnym refaktoringu.",
    "qwen2.5-coder:7b": "Model wyspecjalizowany w kodowaniu. Alternatywa do generowania, wyjaśniania i refaktoryzacji kodu; starsza rodzina niż Qwen3.5.",
    "qwen3.5:2b": "Bardzo lekki pomocnik do krótkich podsumowań i prostych operacji. Nie powinien być głównym agentem dużych projektów.",
    "qwen3-coder-next": "Duży model agentowy do repozytoriów i pracy narzędziowej. Zbyt duży dla obecnych 11 GB VRAM / 16 GB RAM.",
}


class SettingsDialog(QDialog):
    def __init__(self, settings: dict, installed_models: list[str], parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Ustawienia Local Code Studio")
        self.resize(610, 540)
        self.settings = settings.copy()
        self.process: QProcess | None = None
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.url = QLineEdit(str(settings.get("ollama_url", "http://127.0.0.1:11434")))
        form.addRow("Adres Ollama", self.url)
        self.main_model = QComboBox()
        self.main_model.setEditable(True)
        self.helper_model = QComboBox()
        self.helper_model.setEditable(True)
        models = sorted(set(installed_models + list(MODEL_INFO.keys())))
        self.main_model.addItems(models)
        self.helper_model.addItems(models)
        self.main_model.setCurrentText(str(settings.get("main_model", "qwen3.5:9b")))
        self.helper_model.setCurrentText(str(settings.get("helper_model", "qwen3.5:4b")))
        form.addRow("Model główny", self.main_model)
        form.addRow("Model pomocniczy", self.helper_model)
        self.num_ctx = QSpinBox()
        self.num_ctx.setRange(2048, 65536)
        self.num_ctx.setSingleStep(2048)
        self.num_ctx.setValue(int(settings.get("num_ctx", 8192)))
        self.num_ctx.setToolTip("Maksymalny rozmiar roboczej pamięci rozmowy dla pojedynczego wywołania modelu. Większy kontekst zużywa więcej VRAM/RAM.")
        form.addRow("Kontekst (tokeny)", self.num_ctx)
        context_hint = QLabel("Wskazówka dla RTX 2080 Ti 11 GB / 16 GB RAM: zacznij od 8192. Spróbuj 12288–16384 dopiero po sprawdzeniu obciążenia. 32K/64K może wymusić przeniesienie części modelu do RAM i mocno spowolnić pracę.")
        context_hint.setWordWrap(True)
        context_hint.setStyleSheet("color:#9EB8C1; background:#14232E; padding:7px; border-radius:4px;")
        layout.addWidget(context_hint)
        self.keep_alive = QComboBox()
        self.keep_alive.addItems(["5m", "10m", "30m", "0"])
        self.keep_alive.setCurrentText(str(settings.get("keep_alive", "5m")))
        form.addRow("Czas utrzymania modelu", self.keep_alive)
        thinking_hint = QLabel("Thinking: AUTOMATYCZNIE. Dla modeli Qwen3.5 parametr think=True jest zawsze przekazywany. Dla pozostałych modeli Thinking jest włączany tylko wtedy, gdy Ollama potwierdzi obsługę w /api/show lub capabilities. Jeśli model nie deklaruje wsparcia, pole think jest całkowicie pomijane — aplikacja nie wysyła think=false. W burzy mózgów ustawienie jest wykrywane osobno dla każdego wybranego modelu.")
        thinking_hint.setWordWrap(True)
        thinking_hint.setStyleSheet("color:#9ED8CF; background:#14232E; padding:7px; border-radius:4px;")
        layout.addWidget(thinking_hint)
        layout.addLayout(form)

        self.description = QLabel()
        self.description.setWordWrap(True)
        self.description.setStyleSheet("background:#162833; color:#DCE5EC; padding:10px; border-radius:6px;")
        layout.addWidget(self.description)
        self.main_model.currentTextChanged.connect(self._update_description)
        self._update_description(self.main_model.currentText())

        layout.addWidget(QLabel("Katalog modeli – możesz pobrać model lokalnie (wymaga połączenia z internetem):"))
        self.catalog = QTextBrowser()
        self.catalog.setMaximumHeight(125)
        rows = []
        for name, description in MODEL_INFO.items():
            rows.append(f"<b>{name}</b> — {description}")
        self.catalog.setHtml("<br><br>".join(rows))
        layout.addWidget(self.catalog)
        pull_row = QHBoxLayout()
        self.pull_button = QPushButton("Pobierz wybrany model główny")
        self.pull_button.clicked.connect(self._pull_model)
        pull_row.addWidget(self.pull_button)
        self.pull_status = QLabel("Pobieranie odbywa się przez polecenie `ollama pull`.")
        self.pull_status.setWordWrap(True)
        pull_row.addWidget(self.pull_status, 1)
        layout.addLayout(pull_row)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Anuluj")
        cancel.clicked.connect(self.reject)
        save = QPushButton("Zapisz ustawienia")
        save.setObjectName("primaryButton")
        save.clicked.connect(self.accept)
        buttons.addWidget(cancel)
        buttons.addWidget(save)
        layout.addLayout(buttons)

    def _update_description(self, model: str) -> None:
        self.description.setText(MODEL_INFO.get(model, "Model niestandardowy. Sprawdź, czy został pobrany w Ollama i czy obsługuje wywoływanie narzędzi."))

    def _pull_model(self) -> None:
        model = self.main_model.currentText().strip()
        if not model:
            return
        self.pull_button.setEnabled(False)
        self.pull_status.setText(f"Rozpoczynam pobieranie {model}…")
        self.process = QProcess(self)
        self.process.setProgram("ollama")
        self.process.setArguments(["pull", model])
        self.process.readyReadStandardOutput.connect(self._read_pull_output)
        self.process.readyReadStandardError.connect(self._read_pull_output)
        self.process.finished.connect(self._pull_finished)
        self.process.errorOccurred.connect(lambda _error: self._pull_failed("Nie można uruchomić polecenia ollama. Czy Ollama jest zainstalowana i dostępna w PATH?"))
        self.process.start()

    def _read_pull_output(self) -> None:
        if not self.process:
            return
        out = bytes(self.process.readAllStandardOutput()).decode("utf-8", errors="replace")
        err = bytes(self.process.readAllStandardError()).decode("utf-8", errors="replace")
        text = (out + err).strip().splitlines()
        if text:
            self.pull_status.setText(text[-1][:180])

    def _pull_finished(self, code: int, _status) -> None:
        self.pull_button.setEnabled(True)
        self.pull_status.setText("Pobieranie zakończone." if code == 0 else f"Ollama zakończyła pobieranie kodem {code}.")

    def _pull_failed(self, message: str) -> None:
        self.pull_button.setEnabled(True)
        self.pull_status.setText(message)

    def result_settings(self) -> dict:
        return {
            "ollama_url": self.url.text().strip().rstrip("/"),
            "main_model": self.main_model.currentText().strip(),
            "helper_model": self.helper_model.currentText().strip(),
            "num_ctx": self.num_ctx.value(),
            "keep_alive": self.keep_alive.currentText(),
        }
