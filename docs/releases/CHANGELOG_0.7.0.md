# CHANGELOG — Local Code Studio 0.7.0

## Integracja multi-agentów
- Oddzielny pokój „Burza mózgów” znajduje się jako druga zakładka czatu i ma własne wejście, załączniki, transcript oraz historię `.agent/conversations/brainstorm.json`.
- Burza mózgów korzysta z pamięci i plików tego samego projektu; wybór 2–4 ról, wypowiedzi są przekazywane kolejnym agentom, a moderator przygotowuje podsumowanie.
- Statusy i kroki osobnej burzy mózgów trafiają do osobnego czatu, a nie do głównego transcriptu.
- Przycisk `Pomocnik: OFF/ON` włącza lub wyłącza dwuagentową dyskusję read-only w głównym czacie.
- Agenci działają kolejno, aby nie trzymać dwóch modeli jednocześnie w 11 GB VRAM.

## Sterowanie kodowaniem i uruchamianiem
- Domyślnie agent prowadzi rozmowę i analizę. Zapis plików wymaga wyraźnego polecenia implementacji albo ręcznego włączenia `Wymuś kodowanie`.
- Uruchamianie programu/testów wymaga wyraźnego polecenia w wiadomości, aktywnego przełącznika `Uruchamianie: ON` i oddzielnego potwierdzenia polecenia. Sam przełącznik nie uruchamia programu.
- Dodano ochronę przed negacją: „nie dodawaj kodu” i „nie uruchamiaj” nie powinny włączać trybu zapisu/uruchamiania.
- Zapis plików nie otwiera popupów diff. Czat pokazuje nazwę edytowanego pliku; poprzednia wersja jest automatycznie kopiowana do `.agent/backups/`.
- Usunięto przestarzałe klasy okien akceptacji diff i poprawiono opisy narzędzi przekazywane Ollama.

## Czat i layout
- Enter wysyła wiadomość; Shift+Enter tworzy nową linię.
- Przycisk pomocnika jest przełącznikiem OFF/ON.
- Utrzymano regulowane, zapamiętywane szerokości paneli i dodano wyraźne statusy aktywności w odpowiednim pokoju rozmowy.

## Programy i urządzenia
- Prawy panel pozwala wskazać i uruchomić dowolny plik `.exe`; stdout/stderr i kod zakończenia trafiają do konsoli.
- Przycisk `Wyślij logi do agenta` dołącza wyjście procesu do zadania diagnostycznego w trybie tylko do analizy.
- Rozszerzono wykrywanie Windows USB, Bluetooth, Fastboot, iOS/libimobiledevice, Docker, WSL i Kubernetes/kubectl.
- Nowe identyfikatory urządzeń USB/Bluetooth są zgłaszane w czacie; lista obejmuje również Android, COM, iOS i Fastboot.

## Porządek pakietu
- Główny folder ograniczony do plików uruchomieniowych oraz folderów aplikacji/testów/dokumentacji.
- Historia wydań, aktualizacje i PROJECT_HANDOFF znajdują się w `docs/`.
- Usunięto bytecode `__pycache__` z pakietu dystrybucyjnego.

## Weryfikacja
- `python -m compileall -q app tests` — bez błędów.
- `python -m unittest discover -s tests -v` — 45 testów zaliczonych.
- GUI PySide6, realna Ollama, Qt WebEngine, EXE na Windows i fizyczne urządzenia wymagają sprawdzenia na komputerze użytkownika; środowisko przygotowawcze nie ma PySide6.
