# Aktualizacja Local Code Studio 0.9.3 → 0.9.4

## Co zmieniono
Przywrócono dokładne limity burzy mózgów z wersji 0.8.0:

| Model / rola | Tokeny | Timeout | Bezczynność |
|---|---:|---:|---:|
| Qwen3.5 uczestnik | 1600 | 165 s | 45 s |
| Qwen3.5 moderator | 1100 | 150 s | 45 s |
| Coder uczestnik | 480 | 75 s | 28 s |
| Coder moderator | 360 | 55 s | 22 s |
| Pozostałe modele uczestnik | 620 | 95 s | 35 s |
| Pozostałe modele moderator | 440 | 70 s | 28 s |

`BrainstormWorker.request_timeout` ponownie dopuszcza do 240 s, zgodnie z wersją 0.8.0. Limity rodzin modeli nadal ograniczają każde wywołanie do wartości z tabeli.

Nie zmieniono Thinking, wyboru modeli, drugiej rundy polemiki ani obsługi błędów uczestników.

## Instalacja
1. Zamknij Local Code Studio.
2. Rozpakuj patch do głównego folderu programu, np. `N:\Local_Code_Studio`, nadpisując pliki.
3. Nie usuwaj `.venv`, `data` ani folderów projektów.
4. Uruchom `START.bat`. Nie trzeba pobierać modeli ani reinstalować bibliotek.
