# Aktualizacja Local Code Studio 0.9.2 → 0.9.3

## Co zmieniono
Na prośbę użytkownika cofnięto zwiększone limity burzy mózgów. Przywrócone zostały wartości z 0.9.0:

| Model / rola | Tokeny | Timeout | Bezczynność |
|---|---:|---:|---:|
| Qwen3.5 uczestnik | 1600 | 165 s | 45 s |
| Qwen3.5 moderator | 1100 | 150 s | 45 s |
| Pozostałe modele – uczestnik | 620 | 95 s | 35 s |
| Pozostałe modele – moderator | 440 | 70 s | 28 s |

Worker i UI ponownie przekazują maksymalnie 180 s ogólnego timeoutu. Thinking pozostaje bez zmian: Qwen3.5 nadal otrzymuje `think=True`.

## Instalacja
1. Zamknij Local Code Studio.
2. Rozpakuj patch do głównego folderu aplikacji, np. `N:\Local_Code_Studio`, nadpisując pliki.
3. Nie usuwaj `.venv`, `data` ani katalogów projektów.
4. Uruchom `START.bat`. Nie ma potrzeby pobierania modeli ani reinstalowania bibliotek.

Ta poprawka cofa tylko zwiększenia limitów z 0.9.1/0.9.2; nie cofa wyboru modeli, integracji wieloagentowej ani napraw z 0.9.0.
