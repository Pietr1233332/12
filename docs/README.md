# Local Code Studio — dokumentacja użytkownika

## Aktualna wersja: 0.12.0

Local Code Studio jest lokalnym środowiskiem desktopowym do projektowania, kodowania, uruchamiania i audytowania aplikacji. Interfejs jest zbudowany w PySide6, silnik modeli zapewnia Ollama, a podgląd webowy korzysta z Qt WebEngine/Chromium. To niezależny projekt programistyczny — nie łączyć go z oddzielnym projektem multimedialnym.

### Sprzęt i środowisko

- Windows 10/11.
- Zalecany Python 3.11; instalacja pakietów do lokalnego `.venv`.
- Ollama lokalnie.
- Sprzęt referencyjny użytkownika: RTX 2080 Ti 11 GB VRAM, 16 GB RAM.
- Główny model używany do testów: `qwen3.5:9b`; dostępne modele mogą być wybierane z listy lokalnej Ollama.

## Instalacja i aktualizacja

1. Zainstaluj Ollama: https://ollama.com/download.
2. Pobierz wybrany model, np. `ollama pull qwen3.5:9b`.
3. W PowerShell przejdź do katalogu aplikacji i uruchom:

```powershell
cd N:\Local_Code_Studio
.\SETUP.bat
.\START.bat
```

Pakiety Pythona trafiają do `.venv`; modele są przechowywane i zarządzane przez Ollama. Przy aktualizacji PATCH rozpakuj jego zawartość do głównego katalogu instalacji i nadpisz pliki aplikacji. Nie usuwaj `.venv`, `data` ani katalogów projektów.

## Układ aplikacji

- **Lewa kolumna:** drzewo plików i edytor z kartami, numeracją linii i podświetlaniem.
- **Środkowy obszar:** karty `Agent`, `Burza mózgów` oraz `Audytor`; osobny pomocnik konwersacyjny można włączać/wyłączać.
- **Prawa kolumna:** podgląd Chromium, uruchamianie, konsola, urządzenia i logi.
- **Górny pasek:** projekt, model, ustawienia agenta, CPU/RAM/GPU/VRAM, tokeny globalne i projektowe.
- Separatory kolumn i paneli są regulowane myszą, a proporcje zapamiętywane.

## Główny agent: rozmowa, kodowanie i uruchamianie

### `Wyślij`

Zwykła rozmowa i analiza. Agent może omawiać pomysł, czytać pliki projektu, analizować jawnie dołączone pliki i proponować plan. W tym trybie nie dostaje narzędzi zapisu ani uruchamiania.

### `Koduj`

Rozpoczyna implementację na podstawie aktualnej rozmowy, trzech dokumentów warsztatu i/lub checkpointu. Nie trzeba wpisywać dodatkowego tekstu, jeśli istnieje aktywne/wstrzymane zadanie albo wcześniejszy kontekst. Agent zapisuje pliki bez okna diff, informuje w czacie o ścieżkach edytowanych plików i zabezpiecza nadpisywane pliki w `.agent/backups/`.

### Uruchamianie

Jest osobną czynnością. Agent uruchamia program/testy dopiero po wyraźnym poleceniu, włączonym przełączniku i potwierdzeniu konkretnej komendy. W panelu po prawej można ręcznie uruchomić aktywny plik, testy, polecenie projektu lub wskazany `.exe`. Konsola pokazuje stdout/stderr i kod zakończenia; logi można przekazać agentowi.

## Raportowanie postępu i checkpointy

Po każdej operacji narzędziowej główny agent pokazuje:

- **CO ZROBIŁEM** — wyłącznie potwierdzony rezultat, z nazwą pliku lub wynikiem narzędzia.
- **NASTĘPNY ETAP** — konkretne działanie, które agent wykona dalej.

Po zakończeniu etapu agent ma jasno powiedzieć, czy potrzebuje decyzji użytkownika. Jeśli nie, powinien napisać „Nie potrzebuję teraz decyzji”, wskazać następny niewykonany krok i wyjaśnić, że puste kliknięcie `Koduj` kontynuuje roadmapę, a uruchomienie wymaga osobnego polecenia. Nie używać ogólnika „następny etap zależy od użytkownika”.

Checkpoint zadania znajduje się w `.agent/ACTIVE_TASK.json`. Zachowuje pierwotny cel, wykonane działania, pliki odczytane/zapisane, streszczenia odczytów i kolejny krok. Po presji kontekstu agent kompresuje historię, zamiast wracać do początku. Nie powinien odczytywać ponownie Product Brief, Blueprint i Roadmap, jeśli nie zostały zmienione. Jeśli nie może bezpiecznie kontynuować, zapisuje stan `paused` i pokazuje `ZADANIE WSTRZYMANE — POSTĘP ZAPISANY`, a nie fałszywy sukces. Kliknij `Koduj` bez tekstu, aby wznowić.

## Warsztat projektowania aplikacji — Burza mózgów

Warsztat jest opcjonalny. Jego celem nie jest zwykła debata modeli, ale przygotowanie kompletnego planu produktu i budowy aplikacji.

### Cztery etapy i trzy role

1. **Agent 1 — Moderator / Product Owner:** ustala problem, użytkownika, cel, wartość, ograniczenia i pytania otwarte; na końcu wraca, wybiera 2–3 kierunki i finalizuje dokumenty.
2. **Agent 2 — Kreatywny Researcher:** generuje warianty, funkcje, persony, user journey, alternatywy i inspiracje; nie krytykuje pomysłów na starcie.
3. **Agent 3 — Feasibility / Prototyper:** ocenia wykonalność dopiero po eksploracji, wskazuje ryzyka, koszty, zależności oraz szkicuje MVP, architekturę, API i UI.
4. **Agent 1 wraca:** podejmuje decyzję produktową i tworzy trzy obowiązkowe dokumenty.

Każda z trzech ról ma własny wybór modelu Ollama. Agent 1 używa wybranego modelu także do decyzji końcowej. Modele pracują sekwencyjnie, aby nie zajmować jednocześnie VRAM.

### Trzy obowiązkowe rezultaty

Po warsztacie w `.agent/` powinny znaleźć się trzy odrębne pliki:

1. **`PRODUCT_BRIEF.md`** — problem, użytkownicy/persony, cele i wartość, ograniczenia/założenia, rozważone kierunki, rekomendowane MVP, zakres IN/OUT, scenariusze użycia, funkcje, UI i kryteria akceptacji.
2. **`TECHNICAL_BLUEPRINT.md`** — wybrany i alternatywny stack, granice systemu, diagram architektury i diagram sekwencji Mermaid, przepływ danych, konkretne drzewo plików, moduły i odpowiedzialności, model danych z typami i relacjami, kontrakty API, wireframe każdego ekranu, nawigacja, stany UI, bezpieczeństwo, logowanie, wydajność, testy oraz pakowanie/wdrożenie.
3. **`MVP_ROADMAP.md`** — 4–8 uporządkowanych etapów, każde zadanie z zależnościami, plikami/modułami, rezultatem, testami i mierzalnymi kryteriami ukończenia; priorytety MUST/SHOULD/LATER, pierwsze zadania i Definition of Done.

Aplikacja waliduje kompletność dokumentów. Blueprint bez diagramów, konkretnych ścieżek, modelu danych, kontraktów API i wireframe'ów lub Roadmap bez etapów, zadań, testów i Definition of Done nie powinny być oznaczane jako kompletne. Po próbach naprawy niekompletne dokumenty są jawnie oznaczane jako wersje robocze.

Przycisk `Przekaż plan do Agenta` tylko wstawia polecenie do głównego czatu. Kodowanie nadal wymaga osobnego kliknięcia `Koduj`.

## Audytor projektu

Zakładka **Audytor** to osobny, konwersacyjny agent tylko do odczytu. Możesz pytać go o:

- aktualny etap i następne zadania;
- zgodność kodu z Product Brief, Technical Blueprint i Roadmap;
- składnię plików, literówki, nieużywane symbole i niespójności;
- strukturę projektu, architekturę, logi i ryzyka;
- konkretny plik lub zakres linii.

Audytor ma kontekst głównego czatu, rozmowy pomocnika, historii warsztatu oraz własnej rozmowy. Może czytać pliki, wyszukiwać tekst i uruchamiać ograniczoną kontrolę statyczną. Nie ma narzędzi zapisu ani uruchamiania programów.

### Zakres kontroli składni

- Python: parser AST.
- JSON, TOML: parsery standardowej biblioteki.
- XML, XAML, Avalonia `.axaml`, `.csproj`, `.resx`, `.props`, `.targets`: parser XML.
- YAML: PyYAML, jeśli zainstalowany.
- Inne języki: audytor może przeczytać tekst i wskazać podejrzane miejsca, ale bez kompilatora oznacza plik jako wymagający kontroli/kompilacji. Nie twierdzi, że sprawdził składnię C#, JavaScript czy C++ samym odczytem.

## Obsługa plików

Agent może czytać obsługiwane pliki wskazane w drzewie projektu oraz pliki wybrane przez użytkownika przyciskiem `＋ Pliki` (także spoza projektu). Ścieżki spoza projektu są dostępne wyłącznie, gdy użytkownik jawnie je załączył. Sekrety i klucze są blokowane.

### Formaty tekstowe i źródłowe

Python, JavaScript/TypeScript, C/C++, C#, Java, Kotlin, Go, Rust, Swift, PHP, Ruby, Dart, SQL, HTML/CSS/SCSS/SASS/LESS, Vue, Svelte, JSON, YAML, TOML, XML, Markdown, CSV/TSV, logi, PowerShell/BAT/Shell, GraphQL, Protocol Buffers, HTTP/REST i wiele plików konfiguracyjnych.

### .NET, Avalonia i metadane

`.xaml`, `.axaml`, `.csproj`, `.vbproj`, `.fsproj`, `.sln`, `.slnx`, `.resx`, `.props`, `.targets`, `.filters`, `.ruleset`, `.editorconfig`, `.manifest`, `.plist`, `.config`, `Directory.Build.props` i znane dotfiles, np. `.gitignore`, `.gitattributes`, `.gitkeep`.

### Dokumenty i dane

- PDF — tekst do 80 stron; skany bez warstwy tekstowej nie mają OCR.
- DOCX/DOCM — akapity i tabele.
- XLS/XLSX/XLSM — arkusze i wartości komórek (ograniczenie liczby arkuszy/wierszy/kolumn dla ochrony pamięci).
- PPTX/PPTM — tekst i tabele ze slajdów.
- ODT, ODS, ODP — tekst, komórki i slajdy OpenDocument.
- EPUB — treść w kolejności czytania z OPF.
- RTF — ekstrakcja tekstu.
- ZIP — bezpieczny przegląd archiwum w pamięci, bez rozpakowywania na dysk; analizowane są tekstowe wpisy, pliki biurowe/PDF wewnątrz archiwum trzeba dołączyć osobno.
- SQLite (`.db`, `.sqlite`, `.sqlite3`) — schemat tabel/widoków i kolumn w trybie tylko do odczytu; rekordy nie są masowo eksportowane.
- Obrazy PNG/JPG/JPEG/WEBP/BMP/GIF/TIFF — normalizowane przez Pillow i przekazywane jako obraz do modelu vision; GIF używa pierwszej klatki. Obrazy z projektu należy dodać przez `＋ Pliki`, aby zostały przekazane modelowi obrazowemu.

### Limity i bezpieczeństwo plików

- Maksymalnie 10 załączników na wiadomość.
- Limit pojedynczego pliku: 25 MB.
- Ekstrakcja tekstowa ograniczona do 48 000 znaków; wstępny podgląd przekazywany do czatu jest krótszy, a agent może odczytywać fragmenty po `start_line`/`max_lines`.
- Pliki tekstowe w projekcie: limit odczytu 5 MB; dokumenty binarne: limit 25 MB.
- PDF: maksymalnie 80 stron; arkusze: maksymalnie 30 arkuszy, 1500 wierszy i 40 kolumn na arkusz; prezentacje: maksymalnie 120 slajdów.
- ZIP: bezpieczne limity liczby plików i rozmiaru rozpakowanej treści; bez zapisu na dysk.
- Pliki `.env`, klucze prywatne, certyfikaty i typowe pliki sekretów są pomijane.
- `.doc` i stare `.ppt` nie są obsługiwane; zapisz je jako DOCX/PDF lub PPTX/PDF. Skanowane PDF wymagają OCR poza aplikacją.

## Kontekst, tokeny i pamięć

- `TOK: studio` — łączne tokeny całej aplikacji.
- `TOK: projekt` — łączne tokeny bieżącego projektu.
- Pasek `Kontekst` pokazuje użycie ostatniego wywołania modelu względem `num_ctx`, a nie łączną historię rozmowy.
- Zalecany start na RTX 2080 Ti 11 GB / 16 GB RAM: `num_ctx=8192`; testuj 12288/16384 ostrożnie. Szczegóły: [`guides/CONTEXT_SETTINGS.md`](guides/CONTEXT_SETTINGS.md).
- Thinking jest wykrywany per model. Rodzina Qwen3.5 dostaje `think=True`; modele bez potwierdzonej obsługi nie dostają parametru `think`.
- Nie ma sztucznego `num_predict` w burzy mózgów; długość odpowiedzi ustala Ollama. Pozostają tylko timeouty całkowite i bezczynności.
- Pamięć projektu jest zapisywana w `.agent/`; do kontekstu modelu trafiają tylko potrzebne fragmenty. Nie indeksować `.venv`, `node_modules`, cache, modeli i sekretów.

## Urządzenia i podgląd

- Android: ADB/Fastboot, informacje, logcat, APK i transfer plików.
- Raspberry Pi/urządzenia Linux: SSH.
- Arduino/ESP32: porty COM i Arduino CLI.
- Windows/USB/Plug and Play, Bluetooth, iOS przez dostępne narzędzia libimobiledevice, Docker/WSL i inne wykrywane adaptery.
- Operacje zapisujące, instalowanie, wgrywanie firmware i komendy wymagają zgody użytkownika.
- Qt WebEngine zapewnia podgląd HTML/JavaScript, zrzuty ekranu i ograniczoną inspekcję DOM; sterowanie podglądem wymaga włączonego uprawnienia.

## Testy i znane ograniczenia wersji 0.12.0

Testy jednostkowe: `python -m unittest discover -s tests -v`. Kontrola składni: `python -m compileall -q app tests`.

W środowisku przygotowawczym nie było PySide6 ani działającej lokalnej Ollama. Testy jednostkowe i składniowe są uruchomione, ale rzeczywiste renderowanie GUI, integrację Qt WebEngine i generowanie na modelach trzeba sprawdzić na Windows.
