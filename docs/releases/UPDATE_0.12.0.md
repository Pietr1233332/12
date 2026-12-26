# Local Code Studio 0.12.0 — instrukcja aktualizacji

## Przed aktualizacją

1. Zamknij Local Code Studio.
2. Jeśli masz otwarty ważny projekt, wykonaj ręczny backup przyciskiem `Backup projektu`.
3. Zachowaj `.venv`, `data` i katalogi projektów.

## Instalacja PATCH

1. Rozpakuj `Local_Code_Studio_0.12.0_PATCH.zip` do głównego folderu instalacji, np. `N:\Local_Code_Studio`.
2. Zgódź się na nadpisanie plików.
3. W PowerShell uruchom:

```powershell
cd N:\Local_Code_Studio
.\SETUP.bat
.\START.bat
```

Pełny pakiet zawiera kompletną strukturę aplikacji; PATCH zawiera pliki zmienione/dodane w 0.12.0.

## Nowości 0.12.0

- Nowa zakładka **Audytor** — osobny czat read-only z własnym modelem i historią; analizuje kod, dokumentację, historię głównego agenta, pomocnika i warsztatu.
- Audytor ma narzędzia odczytu projektu, wyszukiwania, audytu składni i odczytu plików jawnie dołączonych. Nie może zapisywać ani uruchamiać programów.
- Rozszerzono obsługę dokumentów: PDF, DOCX/DOCM, XLS/XLSX/XLSM, PPTX/PPTM, ODT/ODS/ODP, EPUB, RTF, ZIP i SQLite.
- Główny agent i Audytor potrafią teraz czytać obsługiwane dokumenty wskazane ścieżką w otwartym projekcie; pliki spoza projektu nadal wymagają jawnego załączenia.
- Audyt składni: Python, JSON, TOML, XML/XAML/Avalonia i YAML (jeśli PyYAML dostępny). Inne języki są wyraźnie oznaczane jako wymagające kompilatora/ręcznej inspekcji.
- Kontynuacja zadania ma wykorzystywać checkpointy, listę już odczytanych plików i ich skróty. Nie powtarzaj odczytu Product Brief/Blueprint/Roadmap po kompresji kontekstu, jeśli się nie zmieniły.
- Raport po zakończeniu ma konkretnie określać, czy potrzebna jest decyzja użytkownika. Jeśli nie, agent pisze „Nie potrzebuję teraz decyzji” i opisuje następny krok.

## Zależności

`SETUP.bat` instaluje dodatkowe zależności z `requirements.txt`, w tym `xlrd` do starszych XLS. Wymagane połączenie z internetem lub lokalny cache pip. Nie trzeba pobierać nowego modelu Ollama.

## Ograniczenia

- `.doc` i stare `.ppt` nie są obsługiwane; przekonwertuj je do DOCX/PDF lub PPTX/PDF.
- Skanowane PDF bez warstwy tekstowej nie są OCR-owane.
- Obrazy z projektu należy dodać przez `＋ Pliki`, aby zostały wysłane do modelu vision.
- SQLite jest odczytywany tylko w zakresie schematu tabel/widoków i kolumn.
- Audyt składni nie zastępuje build/test runnera. Kompilację i testy uruchamiaj po osobnym poleceniu i zgodzie.

## Zachowanie danych

Aktualizacja nie usuwa `.venv`, `data`, historii, pamięci `.agent/`, backupów ani projektów. Nie rozpakowuj pełnego archiwum na katalog projektu źródłowego; instaluj tylko do katalogu aplikacji.
