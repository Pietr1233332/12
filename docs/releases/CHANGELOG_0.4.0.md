# CHANGELOG — Local Code Studio 0.4.0

## Podgląd aplikacji webowych

- Dodano osadzony Chromium przez `PySide6-WebEngine` (z awaryjnym QTextBrowser, gdy moduł nie jest dostępny).
- Aktywny HTML/HTM jest renderowany bezpośrednio z bufora edytora; live update po 450 ms.
- Dodano pole adresu do otwierania plików oraz lokalnych serwerów developerskich.
- Dodano przechwytywanie zrzutów ekranu do rozmowy z głównym agentem.
- Agent może sam poprosić o maksymalnie dwa zrzuty na zadanie, które są przekazywane jako obrazy w kolejnej wiadomości modelu.
- Dodano inspekcję DOM: tytuł, URL, tekst widoczny na stronie i lista elementów interaktywnych z selektorami CSS. Wartości pól formularzy nie są odczytywane.
- Dodano jawny przełącznik sterowania stroną przez agenta: kliknięcie selektora CSS i wpisywanie do zwykłych pól tekstowych. Pola password/file/hidden i specjalne typy input są blokowane.
- Komunikaty konsoli JavaScript i błędy strony trafiają do logów.

## Zachowane funkcje

- Układ trzech kolumn i regulowane splittery.
- Lokalny Ollama, agent główny i rozmowny pomocnik.
- Stały dostęp agenta do plików aktualnego projektu, diff przed zapisem.
- Tokeny globalne/per projekt, backup ręczny, pamięć projektu, logi i zasoby.

## Znane ograniczenia

- Aplikacje desktopowe są uruchamiane poza oknem studia; interakcja 0.4 działa tylko w osadzonym Chromium.
- Zrzut ekranu i narzędzia DOM wymagają PySide6-WebEngine.
- W tym środowisku testowano logikę JS i kod Pythona, ale nie wykonano pełnego testu GUI na Windows ani rzeczywistej sesji Qwen/Ollama.
