# Local Code Studio 0.2.0 — zmiany

## Interfejs
- Logi przeniesione z górnego docka do osobnej zakładki `Logi` w prawym panelu.
- Pasek akcji i przyciski zmniejszone, ułożone w kompaktowej belce na górze.
- Zmieniona kolorystyka na ciemny granat z turkusowym akcentem.
- Trzy główne panele są regulowane separatorami; zapamiętywane są także proporcje drzewa i edytora.
- Dodano menu Projekt/Widok i możliwość przywrócenia domyślnego układu.

## Agent i kod
- Zapis pliku przez agenta wymaga teraz obejrzenia obecnej i proponowanej zawartości oraz zatwierdzenia w oknie diff.
- Dodano uruchamianie testów z automatycznym wyborem pytest/unittest.
- Poprawiono ProcessRunner: strumieniowanie wyjścia nie blokuje się na cichym procesie; timeout działa także przy braku wyjścia.
- Procesy uruchomione z UI działają bez automatycznego timeoutu do chwili zatrzymania.

## Testy
- `compileall` bez błędów.
- 4/4 testy pytest zaliczone.
- GUI i integracja Ollama wymagają uruchomienia na Windows — środowisko budowania nie ma PySide6 i nie ma dostępu do PyPI.
