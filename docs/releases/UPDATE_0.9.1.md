# Aktualizacja Local Code Studio 0.9.0 → 0.9.1

## Instalacja
1. Zamknij aplikację.
2. Rozpakuj paczkę do folderu `N:\Local_Code_Studio` i zezwól na nadpisanie plików.
3. Zachowaj `.venv`, `data` i katalogi projektów.
4. Uruchom `START.bat`. Nie ma potrzeby ponownej instalacji zależności.

## Zmiana
Usunięto dodatkowe, krótkie limity dla `qwen2.5-coder:7b`. Model korzysta teraz ze standardowego budżetu burzy mózgów: 620 tokenów / 95 sekund / 35 sekund bezczynności dla uczestnika oraz 440 / 70 / 28 dla moderatora. Qwen3.5 zachowuje większy budżet na Thinking.

## Test
Uruchom burzę mózgów z Coder 7B jako jednym z uczestników i sprawdź, czy może wygenerować pełniejszą wypowiedź. Timeout nadal zabezpiecza przed nieskończonym oczekiwaniem, ale nie jest już specjalnie skrócony dla tego modelu.
