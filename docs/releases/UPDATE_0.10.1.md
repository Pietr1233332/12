# Aktualizacja Local Code Studio 0.10.1

## Co wnosi aktualizacja

Warsztat projektowania aplikacji zapisuje teraz trzy oddzielne dokumenty w pamięci projektu:

- `.agent/PRODUCT_BRIEF.md`
- `.agent/TECHNICAL_BLUEPRINT.md`
- `.agent/MVP_ROADMAP.md`

Przycisk w zakładce warsztatu nazywa się „Przekaż plan do Agenta”. Wstawia do głównego czatu polecenie użycia wszystkich trzech dokumentów. Kodowanie nadal rozpoczyna się dopiero po osobnym kliknięciu „Koduj”.

## Instalacja PATCH

1. Zamknij Local Code Studio.
2. Rozpakuj zawartość `Local_Code_Studio_0.10.1_PATCH.zip` bezpośrednio do katalogu instalacyjnego, np. `N:\Local_Code_Studio`.
3. Zezwól na nadpisanie plików.
4. Nie usuwaj `.venv`, `data` ani katalogów projektów.
5. Uruchom `START.bat`.

SETUP nie powinien wymagać ponownej instalacji bibliotek, ponieważ nie dodano nowych zależności.

## Weryfikacja po aktualizacji

1. Otwórz projekt testowy.
2. Uruchom warsztat i pozwól przejść wszystkim czterem etapom.
3. Sprawdź obecność trzech plików w `.agent/`.
4. Otwórz każdy dokument i sprawdź, czy zawiera właściwą treść, a nie kopię pozostałych.
5. Kliknij „Przekaż plan do Agenta”.
6. Sprawdź, czy główny agent otrzymał polecenie użycia wszystkich trzech dokumentów. Implementację rozpocznij dopiero przyciskiem „Koduj”.

Jeżeli w aktywności pojawi się informacja o wersjach roboczych/fallback, model nie zachował wymaganych znaczników dokumentów. W takim przypadku przejrzyj pliki przed implementacją.
