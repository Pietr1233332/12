# Local Code Studio 0.3.0 — zmiany

## Dodane

- Globalny licznik wejściowych/wyjściowych tokenów Ollama oraz osobny licznik per projekt.
- Statystyki zapisywane w SQLite: `data/usage.sqlite` oraz `<projekt>/.agent/usage.sqlite`.
- Zliczanie metryk wszystkich rund tool calling oraz wywołań modelu pomocniczego na podstawie końcowych danych streamu Ollama.
- CPU dołączony do monitoringu RAM i GPU/VRAM.
- Stałe uprawnienie agenta głównego do odczytu i edycji plików wewnątrz otwartego projektu. Każdy zapis nadal wymaga zatwierdzenia diff.
- Ręczny backup ZIP pod `.agent/backups/manual/`, dostępny przyciskiem `Backup projektu`.
- Osobna, trwała historia konwersacji pomocnika (`.agent/conversations/helper.json`).
- Pomocniczy model konwersacyjny uwzględnia wcześniejsze wiadomości własnego wątku.
- Ustawienia kontekstu zawierają wskazówkę dla RTX 2080 Ti 11 GB / RAM 16 GB.
- Zapis projektu zwraca status, aby backup i checkpoint nie rozpoczynały się po nieudanym zapisie.

## Bezpieczeństwo / zakres

- Agent może czytać i modyfikować pliki wyłącznie w obrębie otwartego katalogu projektu. Odczyt sekretów nadal jest blokowany.
- Zapis pliku: podgląd różnic i zgoda użytkownika.
- Uruchamianie poleceń: wyłączone domyślnie, osobne przełączanie i zgoda na każde polecenie.
- Backup pomija zależności, modele, cache i poprzednie kopie, aby nie pakować `.venv` i nie tworzyć archiwów rekurencyjnych.

## Testy

- compileall: bez błędów składni.
- unittest: 7 testów zaliczonych (w tym odczyt metryk Ollama, trwały licznik tokenów i backup projektu).
- Test GUI/PySide6 oraz rzeczywistego modelu Ollama należy wykonać na komputerze Windows użytkownika.

## Odłożone do 0.5

- Drugi agent analityczny/brainstormingowy czytający całą rozmowę, pamięć i indeks projektu, tworzący niezależną analizę oraz propozycje.
