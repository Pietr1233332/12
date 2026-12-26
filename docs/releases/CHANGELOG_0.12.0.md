# Changelog 0.12.0

## Nowe funkcje

- Dodano rozmowny Audytor projektu jako osobną kartę obok Agenta i warsztatu.
- Audytor otrzymuje kontekst/historię głównego agenta, pomocnika, warsztatu i własnej rozmowy.
- Audytor ma wyłącznie narzędzia read-only: listing, odczyt zakresów plików, wyszukiwanie tekstu, audyt składni, odczyt stanu projektu i plików jawnie załączonych.
- Dodano statyczny audyt parserami dla Python, JSON, TOML, XML/XAML/Avalonia i YAML, z jawnym rozróżnieniem języków bez kompilatora.
- Rozszerzono ekstrakcję dokumentów i danych: PDF, DOCX/DOCM, XLS/XLSX/XLSM, PPTX/PPTM, ODT/ODS/ODP, EPUB, RTF, ZIP, SQLite.
- Rozszerzono `read_project_file` w głównym agencie i Audytorze o odczyt tych formatów wskazanych ścieżką wewnątrz projektu.
- Dodano `xlrd>=2.0` do odczytu XLS.

## Naprawy

- Audytor analizuje historię pomocnika, której brakowało w poprzednim routingu kontekstu.
- Licznik audytu statycznego nie zalicza plików bez kompilatora jako błędów parsera.
- Zakończenie zadania jawnie informuje, czy decyzja użytkownika jest wymagana; gdy nie jest, wskazuje następny krok i sposób kontynuacji.
- Dodatkowe wskazówki promptu wymagają korzystania z checkpointów po kompresji kontekstu i zabraniają wielokrotnego czytania tych samych dokumentów projektowych.

## Warsztat

- Zachowano trzy role Product Owner / Researcher / Feasibility-Prototyper i trzy obowiązkowe dokumenty.
- Walidacja dokumentów wymaga szczegółowej architektury, diagramów, drzewa plików, danych/API, wireframe'ów, stanów UI, etapów i Definition of Done.

## Bezpieczeństwo i limity

- Maks. 10 plików na wiadomość, 25 MB na plik; ekstrakcja tekstu max 48 000 znaków.
- Tekstowe pliki projektu max 5 MB; dokumenty binarne max 25 MB.
- PDF max 80 stron; Excel max 30 arkuszy/1500 wierszy/40 kolumn; prezentacje max 120 slajdów.
- ZIP jest analizowany w pamięci bez rozpakowywania na dysk; bezpieczne ścieżki, limity rozmiaru i pomijanie sekretów.
- Obrazy muszą być jawnie dołączone, aby przekazać payload do modelu vision.

## Walidacja

- `python -m unittest discover -s tests -v`: 135 testów zaliczonych.
- `python -m compileall -q app tests`: bez błędów składni.
- Pełny test GUI PySide6, Qt WebEngine i połączenia z prawdziwymi lokalnymi modelami Ollama wymaga Windows użytkownika; nie wykonywano go w środowisku przygotowawczym.
