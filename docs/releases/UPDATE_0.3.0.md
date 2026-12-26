# Aktualizacja Local Code Studio do 0.3.0

1. Zamknij Local Code Studio 0.2.0.
2. Zalecane: wykonaj kopię folderu aplikacji i zachowaj katalogi projektów.
3. Rozpakuj pełny ZIP `Local_Code_Studio_0.3.0.zip` do folderu aplikacji, ze zgodą na nadpisanie plików.
4. Nie usuwaj `.venv`, `data/settings.json`, `data/usage.sqlite` ani folderów projektów.
5. Uruchom `SETUP.bat` (uzupełnia biblioteki, bez tworzenia nowego środowiska, jeśli `.venv` już istnieje).
6. Uruchom `START.bat`.

## Nowe pliki danych

- `data/usage.sqlite` — globalne sumy tokenów.
- `<projekt>/.agent/usage.sqlite` — suma tokenów danego projektu.
- `<projekt>/.agent/conversations/helper.json` — niezależna rozmowa z pomocnikiem.
- `<projekt>/.agent/backups/manual/` — ręczne archiwa ZIP tworzone przyciskiem `Backup projektu`.

## Ważne

Agent ma stale włączony dostęp do edycji plików w obrębie otwartego projektu. Nie oznacza to nieograniczonego dostępu do całego dysku. Każdy zapis nadal pokazuje diff i wymaga zatwierdzenia. Uruchamianie poleceń pozostaje osobnym uprawnieniem.
