# Local Code Studio 0.11.0 — raport działań, kontynuacja i jakość warsztatu

## Główne zmiany

- Po każdym wywołaniu narzędzia główny agent pokazuje w głównym czacie dwa krótkie punkty: **CO ZROBIŁEM** oraz **NASTĘPNY ETAP**. Raport obejmuje również odmowy i błędy narzędzi; aplikacja nie opisuje nieudanego odczytu lub uruchomienia jako sukcesu.
- Przy końcowym komunikacie agent ponownie podaje zapisane pliki/wykonane działania oraz kolejny krok. Rozróżnienie `ZADANIE ZAKOŃCZONE` i `ZADANIE WSTRZYMANE — POSTĘP ZAPISANY` pozostaje zachowane.
- Czcionka głównego czatu została delikatnie zwiększona do 11 pt; raporty postępu mają 10,5 pt.
- Przycisk **Koduj** obsługuje kliknięcie bez tekstu. Wysyła wewnętrzny sygnał kontynuacji, a aplikacja odtwarza cel z `ACTIVE_TASK.json`, trzech dokumentów warsztatu, historii rozmowy lub dziennika zadania. Użytkownik nie musi dopisywać pustego polecenia.
- Po zbliżeniu się do limitu kontekstu agent automatycznie skraca historię, zachowuje pierwotny cel, raport działań, zapisane pliki i następny krok, a potem kontynuuje. Jeżeli po wielokrotnej kompresji limit nadal blokuje pracę, zapisuje checkpoint i pokazuje komunikat wstrzymania zamiast fałszywego sukcesu. Kliknięcie **Koduj** bez tekstu wznawia zadanie.
- Warsztat projektowy mocniej wymaga użytecznego schematu aplikacji: diagramu architektury i sekwencji, ekranów/wireframe, nawigacji, stanów UI, drzewa plików, modułów i odpowiedzialności, modelu danych, kontraktów API/funkcji, bezpieczeństwa, wydajności, testów i wdrożenia.
- Walidacja `TECHNICAL_BLUEPRINT.md` i `MVP_ROADMAP.md` odrzuca placeholdery i ogólniki. Roadmapa musi zawierać 4–8 etapów, konkretne zadania, zależności, pliki/moduły, wyniki, testy i kryteria ukończenia. Dokumenty niespełniające wymagań są oznaczane jako robocze i nie są przedstawiane jako kompletne.
- Dodano rozszerzoną naprawę dokumentów warsztatu: do dwóch skoncentrowanych prób poprawy na dokument; nieudany rezultat jest jawnie raportowany.
- Dodano/utrzymano obsługę tekstowych plików .NET/Avalonia, m.in. `.xaml`, `.axaml`, `.csproj`, `.sln`, `.resx`, `.props` i `.targets`.

## Bez zmian

- Rozmowa przez **Wyślij** nie dostaje narzędzi zapisu ani uruchamiania.
- **Koduj** rozpoczyna edycję, a uruchamianie programu wymaga osobnego polecenia, przełącznika i zatwierdzenia.
- Brak sztucznego `num_predict` w warsztacie; Thinking nadal jest dobierany osobno dla każdego modelu.
- Model główny, wybór modeli warsztatu, trzy dokumenty produktu, pamięć projektu, backupy, liczniki tokenów i integracje urządzeń pozostają.

## Weryfikacja

- `python -m unittest discover -s tests -q` — 120 testów zaliczonych.
- `python -m compileall -q app tests` — bez błędów składni.
- Test GUI i rzeczywistej komunikacji z Ollama wymagają uruchomienia na Windows; PySide6 nie był dostępny w środowisku przygotowawczym.
