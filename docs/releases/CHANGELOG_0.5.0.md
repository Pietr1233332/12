# CHANGELOG — Local Code Studio 0.5.0

Data wydania: 2026-12-26

## Wieloagentowa burza mózgów

- Dodano tryb `Burza mózgów` w czacie. Użytkownik może wybrać 2, 3 lub 4 uczestników; domyślnie 3.
- Uczestnicy mają osobne role: Architekt systemu, Krytyk techniczny, Inżynier wdrożeniowy oraz opcjonalnie Projektant UX i platform.
- Każdy kolejny agent otrzymuje pierwotny pomysł, skrócony kontekst projektu, wybrane fragmenty ostatniej rozmowy i wcześniejsze wypowiedzi pozostałych uczestników. Instrukcje wymagają odnoszenia się do konkretnych argumentów poprzedników.
- Po dyskusji dodatkowe wywołanie Moderatora przedstawia wspólne ustalenia, różnice zdań, możliwości, ryzyka i rekomendowany plan.
- Wypowiedzi uczestników są pokazywane w głównym czacie na bieżąco, podpisane nazwą roli i modelem.
- Cała dyskusja jest zapisywana w `.agent/tasks/<id>_brainstorm.json`. Nieudana lub anulowana sesja zapisuje również częściowy zapis.
- Uczestnicy korzystają naprzemiennie z modelu głównego i pomocniczego. Wywołania są sekwencyjne; każde używa `keep_alive=0`, więc model nie jest utrzymywany po odpowiedzi. Nie obciążają równocześnie VRAM.
- Jeżeli model pomocniczy nie jest zainstalowany, role pomocnicze korzystają z modelu głównego i panel aktywności informuje o fallbacku.
- Tokeny z każdej wypowiedzi i podsumowania trafiają do globalnego oraz projektowego licznika Ollama.

## Panel aktywności w czacie

- Dodano rozwijany panel `Co robił agent?`.
- Pokazuje cel zadania, zarys planu, statusy, narzędzia, decyzje użytkownika, zmienione pliki, operacje podglądu i wynik.
- Dziennik działań jest zapisywany w `.agent/tasks/<id>_activity.json` i ostatni zapis jest odtwarzany po ponownym otwarciu projektu.
- Panel nie prezentuje ukrytego toku myślenia modelu. Jest to audytowalny zapis wykonanych działań i krótkich uzasadnień.

## Reset projektu

- Dodano `Projekt → Wyczyść projekt i zacznij od nowa…`.
- Reset czyści rozmowę główną, rozmowę pomocnika, pamięć agenta, zadania, dzienniki aktywności, indeks, stan projektu i projektowy licznik tokenów.
- Tworzenie backupu przed resetem jest domyślnie zaznaczone.
- Usuwanie kodu jest osobną, domyślnie wyłączoną opcją. Bez jej zaznaczenia kod źródłowy pozostaje nietknięty.
- Przy opcji usuwania plików źródłowych zachowywane są: `.venv`, `venv`, `env`, `node_modules`, `.git` oraz `.agent/backups`.
- Operacja wymaga wpisania `WYCZYŚĆ`. Globalny licznik tokenów studia pozostaje bez zmian.

## Pamięć i kontekst

- Agent brainstorm pobiera tylko ograniczony kontekst: pamięć, listę plików, wybrane manifesty/README/pliki wejściowe oraz ostatnie wiadomości rozmowy.
- Pliki sekretów i kluczy nie są włączane do kontekstu projektu.
- Zależności aplikacji nie uległy zmianie; wersja 0.5 korzysta z istniejącego PySide6, Qt WebEngine, Ollama i pozostałych pakietów.

## Testy

- `python -m compileall -q app tests` — bez błędów.
- `python -m unittest discover -s tests -v` — 18 testów zaliczonych.
- Testy obejmują wybór ról, przekazywanie dyskusji pomiędzy agentami, prompt moderatora, reset pamięci, opcjonalne czyszczenie kodu, zachowanie środowisk i backupów.
- Test natywnego GUI, rzeczywistego Ollama i przepływu QThread wymaga uruchomienia na Windows z lokalnym środowiskiem użytkownika.
