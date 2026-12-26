# Local Code Studio — PROJECT HANDOFF

## Aktualny stan

- Aktualna wersja przygotowana: **0.12.0**.
- Projekt: lokalne IDE desktopowe Windows z agentem Ollama; nie łączyć z oddzielnym projektem multimedialnym/wideo/social.
- Środowisko użytkownika: Windows, RTX 2080 Ti 11 GB VRAM, 16 GB RAM, Python 3.11, Ollama.
- Katalog instalacji użytkownika: zwykle `N:\Local_Code_Studio`.
- Główne technologie: Python + PySide6, Qt WebEngine/Chromium, requests/Ollama, SQLite/Markdown, Git, `.venv`.
- Główny model referencyjny: `qwen3.5:9b`; dostępne modele: `qwen2.5-coder:7b`, `gemma3:12b`, `qwen3-vl:8b`, `qwen3:8b`, `qwen3.5:9b`.
- Modele pracują sekwencyjnie, aby nie zajmować równolegle 11 GB VRAM.

## Wymagania użytkownika — zachować

1. Aplikacja desktopowa, nie przeglądarkowa; wszystkie pliki aplikacji w jednym folderze z `.venv`; root folder minimalny, dokumentacja w `docs/` i `docs/releases/`.
2. Trzy główne panele: edytor po lewej, czat pośrodku, uruchamianie/podgląd/urządzenia po prawej; regulowane separatory i zapamiętywanie proporcji.
3. Górny pasek: projekt, ustawienia agenta, wybór modelu, CPU/RAM/GPU/VRAM i globalne/projektowe liczniki tokenów. Logi w osobnej zakładce.
4. Główny czat: `Wyślij` = rozmowa/analiza bez zapisów; `Koduj` = jawny start implementacji, może działać bez tekstu na podstawie historii/checkpointu; uruchamianie jest osobne i wymaga wyraźnego polecenia, przełącznika i potwierdzenia.
5. Agent ma dostęp do projektu przez narzędzia odczytu/zapisu; zapis raportuje plik w czacie i zabezpiecza poprzednią treść w `.agent/backups/`, bez wyskakujących okien diff.
6. Po każdej operacji główny agent raportuje `CO ZROBIŁEM` i `NASTĘPNY ETAP`; wynik ma odzwierciedlać rzeczywisty sukces/błąd.
7. Po ukończeniu etapu agent ma konkretnie wyjaśnić, czy potrzebuje decyzji użytkownika. Jeśli nie — napisać „Nie potrzebuję teraz decyzji”, wskazać następny krok i jak go uruchomić. Nie używać ogólnika „zależy od użytkownika”.
8. Pamięć projektu na dysku, checkpointy po kompresji kontekstu, kontynuacja bez ponownego czytania tych samych dokumentów. Brak fałszywego „Zadanie zakończone”, jeśli nie było implementacji; w takim przypadku checkpoint i status paused.
9. Opcjonalny warsztat projektowy z trzema rolami i obowiązkowymi dokumentami Product Brief, Technical Blueprint, MVP Roadmap.
10. Osobny czat Audytora tylko do odczytu, z historią głównego czatu, pomocnika, warsztatu i własnej rozmowy.
11. Załączanie plików spoza projektu przez jawny wybór; agent może czytać wyłącznie pliki wybrane przez użytkownika poza projektem.
12. Obsługa wielu typów plików źródłowych i dokumentów; bezpieczeństwo sekretów; obsługa .NET/Avalonia XAML.
13. Opcjonalny pomocnik rozmowny, burza mózgów/workshop i audytor nie powinny uruchamiać modeli równolegle na GPU.
14. Zarządzanie RAM/VRAM, rozładowywanie Ollama, kontekst per request, tokeny globalne i projektowe.
15. Urządzenia: Android, Raspberry Pi/SSH, Arduino/ESP32/COM, USB/Bluetooth, WSL/Docker i dalsze adaptery; zapisujące operacje wymagają potwierdzenia.
16. Użytkownik ma ręcznie tworzyć backup projektu w `.agent/backups/manual/`; reset rozmowy nie powinien kasować źródeł domyślnie.

## Zmiany 0.12.0

### 1. Audytor projektu

- Dodano osobny tab `Audytor` obok głównego agenta i warsztatu.
- Audytor ma własny model, historię, wejście, załączniki, anulowanie, status i strumień tokenów.
- Narzędzia wyłącznie read-only: `list_project_files`, `read_project_file`, `search_project_text`, `check_project_syntax`, `inspect_project_status`, `read_attached_file`.
- Audytor otrzymuje historię głównego agenta, pomocnika i warsztatu oraz historię własną.
- Może sprawdzać etap/roadmapę, strukturę, spójność z dokumentami, literówki i parsery dostępne w aplikacji. Nie zapisuje i nie uruchamia programów.

### 2. Rozszerzona obsługa plików

- Nowy wspólny czytnik `app/core/attachments.py::read_project_file_content()` pozwala zarówno AgentWorker, jak i AuditorWorker czytać pliki dokumentów wskazane względną ścieżką wewnątrz projektu.
- Tekst/kod i pliki .NET/Avalonia są nadal obsługiwane przez `is_supported_text_file()`.
- Dokumenty i dane: PDF, DOCX/DOCM, XLS/XLSX/XLSM, PPTX/PPTM, ODT/ODS/ODP, EPUB, RTF, ZIP i schemat SQLite.
- Poza projektem nadal dostępne są tylko jawnie załączone pliki (`read_attached_file`).
- Obrazy trzeba dodać przez `＋ Pliki`, żeby payload image został przekazany modelowi vision; narzędzie `read_project_file` zwraca taką wskazówkę dla pliku graficznego.
- Limity: 25 MB dokument binarny, 5 MB tekst z projektu, 48K znaków ekstrakcji, 10 załączników; PDF 80 stron; Excel 30 arkuszy × 1500 wierszy × 40 kolumn; PPT 120 slajdów; ZIP bez zapisywania na dysk i z limitami bezpieczeństwa.
- Starsze `.doc` i `.ppt` nie są obsługiwane. Skanowane PDF nie mają OCR. SQLite tylko schemat, bez masowego eksportu rekordów.
- `xlrd>=2.0` dodany do requirements.

### 3. Audyt składni

- `app/core/file_audit.py` obsługuje parsery Python AST, JSON, TOML, XML/XAML/Avalonia i YAML (jeśli PyYAML dostępny).
- Pozostałe języki są oznaczane jako tekstowo przejrzane bez kompilatora, a nie jako poprawne składniowo.
- Rozdzielono liczbę błędów parsera od liczby plików wymagających ręcznej inspekcji/kompilatora.

### 4. Kontynuacja i raportowanie

- Agent zapisuje `.agent/ACTIVE_TASK.json`: pierwotny cel, działania, pliki odczytane/zapisane, fragmenty odczytu, następny krok, stan.
- Kompresja kontekstu przekazuje checkpoint, odczytane ścieżki i streszczenia; agent ma nie czytać ponownie dokumentów Product Brief/Blueprint/Roadmap, jeśli nie zostały zmienione.
- Windowsowe porównanie ścieżek jest case-insensitive, aby uniknąć powtórnego odczytu przez różnicę wielkości liter.
- Puste `Koduj` wznawia zadanie active/paused/interrupted/context_compacted. Po wyczyszczeniu rozmowy checkpoint jest archiwizowany, by nie wznowić starego zadania automatycznie.
- Po ukończeniu agent powinien napisać, czy potrzebuje decyzji. Jeśli nie, używa jasnego komunikatu „Nie potrzebuję teraz decyzji” i wskazuje sposób kontynuacji.

### 5. Warsztat produktu

- Trzy role: Product Owner → Kreatywny Researcher → Feasibility/Prototyper → Product Owner finalizuje.
- Trzy odrębne artefakty: `.agent/PRODUCT_BRIEF.md`, `.agent/TECHNICAL_BLUEPRINT.md`, `.agent/MVP_ROADMAP.md`.
- Walidacja Blueprint: architektura + sequence diagram, konkretne drzewo plików i odpowiedzialności, model danych z typami/relacjami, kontrakty API, wireframe i stany UI, security/performance/logowanie/testy/build.
- Walidacja Roadmap: 4–8 etapów, każde z min. 2 konkretnymi zadaniami, zależnościami, modułami, rezultatami, testami i mierzalnymi kryteriami, MUST/SHOULD/LATER, Definition of Done.
- Brakujące dokumenty są jawnie oznaczone jako robocze po dwóch próbach naprawy; nie nazywać ich kompletnymi.
- Kliknięcie `Przekaż plan do Agenta` tylko prefilluje główny czat; kodowanie nadal wymaga `Koduj`.

## Aktualna struktura katalogów

```text
Local_Code_Studio/
├── START.bat
├── SETUP.bat
├── SETUP.ps1
├── VERSION.txt
├── requirements.txt
├── README.md
├── app/
│   ├── agent/
│   │   ├── agent_worker.py
│   │   ├── auditor_worker.py
│   │   └── ollama_client.py
│   ├── core/
│   │   ├── attachments.py
│   │   ├── brainstorm.py
│   │   ├── file_audit.py
│   │   ├── project.py
│   │   └── task_continuation.py
│   ├── devices/
│   └── ui/
├── docs/
│   ├── README.md
│   ├── PROJECT_HANDOFF.md
│   ├── guides/CONTEXT_SETTINGS.md
│   └── releases/
├── tests/
└── tools/
```

## Najważniejsze pliki kodu

- `app/ui/main_window.py` — integracja workerów, tabów, projektów, akcji i historii.
- `app/ui/chat_panel.py` — czaty Agent/Burza mózgów/Audytor, formularze i kontrolki.
- `app/agent/agent_worker.py` — główne pętle model/narzędzia, uprawnienia, zapis i checkpoint.
- `app/agent/auditor_worker.py` — rozmowny Audytor read-only.
- `app/agent/brainstorm_worker.py` — warsztat; sekwencyjne wywołania modeli.
- `app/agent/ollama_client.py` — Ollama API, model metadata, Thinking, tool schemas i usage.
- `app/core/attachments.py` — bezpieczna ekstrakcja plików, załączniki i czytnik projektowy.
- `app/core/file_audit.py` — statyczny audyt parserami.
- `app/core/brainstorm.py` — role, prompt, parser, walidator i zapis trzech dokumentów.
- `app/core/task_continuation.py` — kompresja kontekstu, checkpoint, opis działań.
- `app/core/project.py` — pamięć projektu, indeks, reset/backup, klasyfikator tekstu.

## Kontekst i modele

- Sprzęt: RTX 2080 Ti 11 GB VRAM, RAM 16 GB.
- Zalecany `num_ctx=8192`; 12288/16384 testować ostrożnie, 32768+ nie jest ustawieniem domyślnym.
- Qwen3.5: `think=True` (wymuszone dla tej rodziny); inne modele otrzymują `think` tylko jeśli metadane Ollama potwierdzają obsługę.
- Brainstorm bez `num_predict`, długość wyjścia jest po stronie Ollama; limity czasu z 0.10.0 pozostają bez zmian.
- Modele pracują sekwencyjnie; po nieudanych/przerwanych rundach aplikacja próbuje rozładować model przez Ollama `keep_alive: 0`.
- Użytkownik ma obecnie: qwen2.5-coder:7b, gemma3:12b, qwen3-vl:8b, qwen3:8b, qwen3.5:9b.

## Testy i ograniczenia środowiska

- Bieżące polecenie testów: `python -m unittest discover -s tests -v`.
- Kontrola składni: `python -m compileall -q app tests`.
- W tej sesji: 135 testów zaliczonych (w tym odczyt ODS/ODP/EPUB/XLS, Audytor, formaty dokumentów i kontynuacja).
- PySide6 nie był dostępny w środowisku przygotowawczym. Nie twierdzić, że renderowanie GUI, Qt WebEngine i działanie prawdziwej instancji Ollama zostały tu sprawdzone.

## Następne kroki na Windows użytkownika

1. Zainstalować PATCH/full 0.12.0 i sprawdzić zakładkę Audytor: wybór modelu, własna historia, odczyt historii głównej/pomocnika/warsztatu.
2. W projekcie testowym wskazać przez `read_project_file` dokumenty PDF, DOCX, XLSX, PPTX, ODS/ODT/ODP, EPUB, ZIP i SQLite; sprawdzić poprawność fragmentów i limity.
3. Dodać obraz przez `＋ Pliki` i sprawdzić model vision.
4. Uruchomić audyt statyczny projektu; sprawdzić, czy Python/JSON/TOML/XML błędy są raportowane, a C#/TS bez kompilatora są oznaczone jako manual inspection.
5. Wznowić zadanie po sztucznym zapełnieniu kontekstu; sprawdzić, że agent nie odczytuje ponownie tych samych trzech dokumentów i nie oznacza zadania jako zakończonego bez zapisu.
6. Sprawdzić .NET/Avalonia (`App.axaml`, `.csproj`, `.sln`, `.props`) oraz prawdziwy build po osobnym poleceniu Uruchom.
7. Sprawdzić wizualnie większą czcionkę czatu, szerokości splitterów, układ nowego taba Audytor i prawą konsolę.

## Kandydaci na kolejne wydanie

- LSP/language servers dla C#, TypeScript, Rust i innych języków.
- Głębszy audyt semantyczny (symbol references, unused imports, static analyzers) po instalacji odpowiednich narzędzi.
- Uruchamianie kompilatorów/test runnerów z wykrywaniem środowiska projektu, zawsze po zgodzie.
- Ulepszona analiza obrazów projektowych z automatycznym przekazywaniem obrazów z projektu do modelu vision.
- Dalsze dopracowanie schematów warsztatu i walidacji diagramów.

## Izolacja projektu

Nie dodawać funkcji tworzenia filmów, postów, kanałów YouTube/Facebook ani procesów multimedialnego studia AI. Local Code Studio dotyczy lokalnego kodowania, audytu, uruchamiania i urządzeń programistycznych.
