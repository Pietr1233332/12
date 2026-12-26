# CHANGELOG — Local Code Studio 0.8.0

## Thinking wykrywany osobno dla każdego modelu
- Dodano wykrywanie parametrów thinking przez Ollama `POST /api/show`.
- Model główny używa thinking automatycznie, jeśli metadane modelu deklarują `true` lub obsługiwany poziom tekstowy.
- Dla pomocników, uczestników burzy mózgów i moderatora możliwości są sprawdzane oddzielnie.
- Dla modeli bez wsparcia albo bez metadanych parametr `think` jest całkowicie pomijany; aplikacja nie wysyła `think=false`.
- Przy poziomach nazwanych wybierany jest najwyższy jawnie deklarowany poziom z listy `max`, `high`, `medium`, `low`.
- Usunięto ręczny przełącznik thinking z ustawień; sposób pracy jest automatyczny i zależny od modelu.

## Rozdzielenie rozmowy i kodowania
- `Wyślij` zawsze uruchamia rozmowę/analizę bez zapisu plików.
- Dodano przycisk `Koduj` obok `Wyślij`; wyłącznie on udostępnia modelowi narzędzia zapisu.
- W trybie rozmowy model nie otrzymuje schematów narzędzi `write_project_file`, `write_project_files` ani `run_project_command`.
- Po kliknięciu `Koduj` agent otrzymuje wcześniejszą historię rozmowy i może realizować uzgodniony plan.
- Narzędzie uruchamiania jest przekazywane oddzielnie tylko przy jawnym żądaniu uruchomienia i włączonym przełączniku `Uruchamianie`.
- Pomocnik pozostaje tylko do odczytu.

## Analiza plików spoza projektu
- Zmieniono przycisk załączników na `Pliki / analiza zewnętrzna`.
- Można dołączać pliki z dowolnej lokalizacji, nie tylko z katalogu projektu.
- Dodano kontrolowany tool `read_attached_file`: agent może odczytywać wyłącznie pliki jawnie wybrane przez użytkownika.
- Obsługiwane typy tekstowe/kod, PDF, DOCX i obrazy (analiza wizualna przez model obsługujący obrazy).
- Dla PDF i DOCX dodano `pypdf` i `python-docx`.
- Dodano odczyt wybranych zakresów linii dla większych załączników; wielkość wejściowa ograniczona do 5 MB.
- Odczyt sekretów, kluczy i niezałączonych ścieżek pozostaje zablokowany.

## Kontekst i zakończenie zadania
- Dodano pasek wykorzystania kontekstu w nagłówku czatu: tokeny wejściowe / limit oraz procent zapełnienia.
- Wskaźnik korzysta z rzeczywistego `prompt_eval_count` raportowanego przez Ollama i aktualizuje się po każdym wywołaniu modelu, także w rozmowie pomocniczej i burzy mózgów.
- Dodano wyraźny komunikat `ZADANIE ZAKOŃCZONE` z identyfikatorem zadania po prawidłowym zakończeniu pracy agenta.
- Błędy i anulowanie nadal są raportowane osobno.

## Zachowane funkcje
- Natywne GUI PySide6, edytor, czat, Chromium, logi, projekty, pamięć `.agent`, ręczne backupy, liczniki tokenów, agenci pomocniczy i urządzenia.
- Główny folder pozostaje minimalny; dokumentacja i changelogi są w `docs/`.
