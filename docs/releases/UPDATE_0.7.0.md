# Aktualizacja Local Code Studio do 0.7.0

## Instalacja
1. Zamknij Local Code Studio.
2. Rozpakuj całe archiwum 0.7.0 do folderu aplikacji, np. `N:\Local_Code_Studio`, i zezwól na nadpisanie plików programu.
3. Zachowaj istniejący `.venv`, `data` i katalogi swoich projektów. Nie usuwaj ich.
4. W PowerShell uruchom `cd N:\Local_Code_Studio`, następnie `.\SETUP.bat` i `.\START.bat`. W CMD użyj `SETUP.bat` i `START.bat`.
5. Nie trzeba pobierać nowego modelu. Qwen3.5 9B pozostaje modelem głównym; Qwen3.5 4B jest opcjonalnym pomocnikiem.

## Co się zmieniło
- Osobny czat burzy mózgów przypisany do tego samego projektu; wybór 2–4 agentów, własna historia i widoczne wypowiedzi między agentami.
- Przełącznik `Pomocnik: OFF/ON` w głównym czacie uruchamia dwuagentową dyskusję read-only.
- Enter wysyła; Shift+Enter wstawia nową linię.
- Agent rozmawia domyślnie; koduje po wyraźnym poleceniu albo po ręcznym użyciu `Wymuś kodowanie`. Pytania „jak naprawić?” / „jak uruchomić?” nie są interpretowane jako polecenia.
- Programy i testy uruchamia dopiero na wyraźne polecenie; każda komenda nadal wymaga potwierdzenia.
- Nie ma wyskakujących okien diff. W czacie widać ścieżkę edytowanego pliku, a stara treść jest automatycznie kopiowana do `.agent/backups/`.
- Prawy panel ma `Uruchom EXE…` i `Wyślij logi do agenta`.
- Dodano wykrywanie USB, Fastboot, iOS, Docker, WSL i Kubernetes.
- Historia wydań i handoff znajdują się w `docs/`; główny folder jest mniejszy.

## Pierwsze testy na Windows
1. Otwórz pusty projekt i zadaj pytanie: „Jakie technologie polecasz do aplikacji monitorującej zasoby?”. Agent powinien tylko rozmawiać i nie tworzyć plików.
2. Wydaj wyraźne polecenie: „Stwórz MVP aplikacji monitorującej CPU, GPU, RAM, temperatury i użycie dysków”. Agent powinien wyświetlać w czacie ścieżki edytowanych plików; nie powinno być okna diff.
3. Wydaj polecenie „Uruchom aplikację” lub „Uruchom testy”. Agent powinien poprosić o potwierdzenie polecenia.
4. Otwórz `Burza mózgów`, wybierz trzech uczestników i zadaj pytanie. Sprawdź, czy kolejne wypowiedzi odnoszą się do poprzedników i pozostają w oddzielnym czacie.
5. W głównym czacie włącz `Pomocnik: ON`, wyślij pytanie i sprawdź wymianę dwóch agentów. Wyłącz przełącznik, aby wrócić do pojedynczego agenta.
6. W prawym panelu uruchom testowy `.exe`. Jeśli aplikacja wypisuje błędy do stdout/stderr, kliknij `Wyślij logi do agenta`. Dla GUI, które nie zapisuje wyjścia do konsoli, dołącz log aplikacji lub zrzut ekranu.
7. Sprawdź `Urządzenia`; instalacja APK, wgrywanie firmware i zdalne polecenia wymagają potwierdzenia.

## Weryfikacja
- 45 testów jednostkowych zaliczonych.
- Kontrola składni Pythona zakończona bez błędów.
- GUI i integracja z rzeczywistym Ollama nie mogły być uruchomione w środowisku przygotowawczym. Konieczny test na Windows.
