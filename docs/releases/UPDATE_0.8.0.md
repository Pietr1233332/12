# Aktualizacja Local Code Studio 0.7.0 → 0.8.0

## Przed aktualizacją
1. Zamknij Local Code Studio.
2. Opcjonalnie wykonaj ręczny backup ważnego projektu przyciskiem `Backup projektu`.

## Instalacja
1. Rozpakuj zawartość ZIP do folderu aplikacji, np. `N:\Local_Code_Studio`.
2. Zezwól na nadpisanie plików programu.
3. **Nie usuwaj** `.venv`, `data` ani katalogów projektów.
4. W PowerShell uruchom:

```powershell
cd N:\Local_Code_Studio
.\SETUP.bat
.\START.bat
```

`SETUP.bat` zaktualizuje zależności w istniejącym `.venv`. Dodano `pypdf` i `python-docx` do odczytu PDF/DOCX. Wymagane może być połączenie z internetem lub lokalny cache pip.

## Co sprawdzić po aktualizacji
1. W ustawieniach wybierz główny model. Thinking jest teraz wykrywany automatycznie przez `/api/show`.
2. Wyślij zwykłą wiadomość przyciskiem `Wyślij`: model ma rozmawiać, analizować i nie zapisywać plików.
3. Omów plan, a następnie kliknij `Koduj`: dopiero wtedy model powinien uzyskać narzędzia zapisu.
4. Wskaż jawnie plik spoza projektu przyciskiem `Pliki / analiza zewnętrzna`. Poproś agenta o analizę lub o odczyt konkretnego zakresu.
5. Sprawdź pasek `Kontekst` po odpowiedzi modelu — pokazuje tokeny wejściowe ostatniego wywołania w stosunku do ustawionego limitu.
6. Po zakończeniu zadania powinien pojawić się komunikat `ZADANIE ZAKOŃCZONE`.

## Zasady działania
- `Wyślij`: rozmowa/analiza, bez narzędzi zapisu i uruchamiania.
- `Koduj`: edycja plików, z automatycznym backupem nadpisywanych plików.
- Uruchamianie: wymaga osobnego, jednoznacznego polecenia, przełącznika `Uruchamianie: ON` i osobnego potwierdzenia dokładnej komendy.
- Thinking: parametr jest wysyłany tylko wtedy, gdy `/api/show` potwierdza obsługę przez dany model. Przy braku wsparcia pole `think` jest pomijane.

## Zachowanie danych
Aktualizacja nie usuwa pamięci projektów, historii rozmów, backupów, ustawień ani istniejących projektów. Nie zastępuj ręcznie folderów `.agent` w otwartych projektach.
