# Local Code Studio 0.10.1 — komplet dokumentów warsztatu

## Najważniejsza zmiana

Warsztat projektowania aplikacji nie kończy się już na pojedynczym Product Brief. Product Owner przygotowuje trzy oddzielne artefakty:

1. `.agent/PRODUCT_BRIEF.md` — problem, użytkownik, wymagania, zakres MVP, UI i kryteria akceptacji.
2. `.agent/TECHNICAL_BLUEPRINT.md` — stack, architektura, moduły, przepływ danych, model danych, API/integracje, bezpieczeństwo, logowanie, testy i deployment.
3. `.agent/MVP_ROADMAP.md` — etapy, zadania, zależności, deliverables, testy, MUST/SHOULD/LATER i Definition of Done.

## Zmiany techniczne

- Prompt końcowy Product Ownera wymaga trzech precyzyjnie oznaczonych bloków dokumentów.
- Dodano parser i zapis trzech osobnych plików do `.agent/`.
- W przypadku złego formatu odpowiedzi aplikacja tworzy jawne dokumenty robocze/fallback i zapisuje ostrzeżenie w aktywności.
- `CURRENT_STATE.json` oraz `.agent/CHANGELOG.md` są aktualizowane o ścieżki wszystkich trzech dokumentów.
- Pamięć projektu priorytetyzuje wszystkie trzy dokumenty.
- Agent implementujący pobiera do kontekstu do 5600 znaków pamięci projektu i ma wyraźne polecenie odczytania pełnych dokumentów przed rozpoczęciem implementacji.
- Przycisk zmieniono na „Przekaż plan do Agenta”; nadal nie uruchamia kodowania. Kodowanie wymaga osobnego kliknięcia „Koduj”.

## Bez zmian

- Role i kolejność warsztatu.
- Wybór modeli dla trzech ról.
- Thinking i sekwencyjne uruchamianie modeli.
- Timeouty 0.10.0.
- Brak `num_predict` w warsztacie.
- Warsztat pozostaje opcjonalny, tylko do odczytu i nie uruchamia programów.
