# Aktualizacja Local Code Studio 0.9.1 → 0.9.2

## Instalacja
1. Zamknij aplikację.
2. Rozpakuj ZIP do folderu `N:\Local_Code_Studio` i zezwól na nadpisanie plików.
3. Zachowaj `.venv`, `data` i katalogi projektów.
4. Uruchom `START.bat`. Nie ma potrzeby ponownej instalacji zależności.

## Zmiana limitów
Wszystkie modele bez Thinking otrzymały większe wspólne limity: uczestnik 1100 tokenów / 200 sekund / 60 sekund bezczynności; moderator 800 tokenów / 160 sekund / 50 sekund bezczynności. Qwen3.5 zachowuje budżet dla Thinking: uczestnik 1600 tokenów / do 220 sekund / 60 sekund bezczynności; moderator 1100 tokenów / do 190 sekund / 60 sekund bezczynności. Maksymalny timeout żądania burzy mózgów wynosi teraz 240 sekund.
