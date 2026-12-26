# Aktualizacja Local Code Studio do 0.4.0

## Co dodaje 0.4.0

1. Chromium osadzony w aplikacji przez `PySide6-WebEngine`.
2. Podgląd HTML/HTM na żywo z bufora edytora (odświeżenie po około 450 ms, bez zapisu pliku).
3. Pasek adresu do otwierania plików i serwerów developerskich, np. `http://localhost:3000`.
4. Zrzuty ekranu wysyłane do agenta ręcznie przyciskiem lub przez narzędzie agenta (maksymalnie 2 na jedno zadanie).
5. Inspekcja DOM przez agenta: tytuł, URL, tekst strony i selektory CSS interaktywnych elementów.
6. Opcjonalne klikanie i wpisywanie przez agenta po włączeniu checkboxa `Zezwól agentowi klikać i wpisywać w podglądzie`. Domyślnie wyłączone.
7. Odczyt błędów konsoli JavaScript w zakładce `Logi`.

## Instalacja na istniejącej kopii

1. Zamknij Local Code Studio.
2. Zrób kopię folderu aplikacji, jeżeli chcesz mieć możliwość szybkiego powrotu do 0.3.0.
3. Rozpakuj cały ZIP 0.4.0 do folderu `N:\Local_Code_Studio` (albo aktualnego folderu instalacji) i zezwól na nadpisanie plików aplikacji.
4. **Nie usuwaj** `.venv`, `data`, ustawień ani katalogów projektów.
5. Otwórz PowerShell w folderze aplikacji i uruchom:

```powershell
.\SETUP.bat
.\START.bat
```

`SETUP.bat` instaluje dodatkową zależność `PySide6-WebEngine` do istniejącego `.venv`. Instalacja wymaga internetu lub cache pip. Nie pobiera dodatkowego modelu Ollama.

## Pierwszy test po aktualizacji

1. Otwórz projekt i plik `.html`.
2. Zmień tekst lub kolor w HTML w lewym edytorze — po około pół sekundy powinien zaktualizować się podgląd po prawej, bez zapisywania pliku.
3. Naciśnij `Wyślij zrzut do agenta` i sprawdź, czy Qwen opisuje widok.
4. Włącz `Zezwól agentowi klikać i wpisywać w podglądzie`; poproś agenta o sprawdzenie przycisku lub pola tekstowego. Wyłącz opcję po zakończeniu testu.
5. Wpisz w pasku adresu podglądu adres lokalnego serwera, np. `http://localhost:3000`, jeżeli projekt uruchamia się przez Vite/React/Node lub inny serwer developerski.

## Ważne ograniczenie

Interakcja agenta działa w osadzonym podglądzie aplikacji webowych. Programy desktopowe uruchamiane w osobnym oknie Windows nadal nie są w tej wersji zdalnie sterowane ani automatycznie przechwytywane. Nie włączaj sterowania podglądem na stronach z wrażliwymi danymi; agent ma dostęp do kliknięć i wpisywania w aktualnie otwartej stronie.
