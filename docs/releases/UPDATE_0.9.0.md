# Aktualizacja Local Code Studio 0.8.0 → 0.9.0

## Przed aktualizacją
1. Zamknij Local Code Studio.
2. Opcjonalnie wykonaj ręczny backup projektu przyciskiem `Backup projektu`.

## Instalacja
1. Rozpakuj ZIP do folderu aplikacji, np. `N:\Local_Code_Studio`.
2. Zezwól na nadpisanie plików programu.
3. Nie usuwaj `.venv`, `data` ani katalogów projektów.
4. W PowerShell uruchom:

```powershell
cd N:\Local_Code_Studio
.\SETUP.bat
.\START.bat
```

## Co nowego
- Burza mózgów ma selektor modelu dla każdego uczestnika i Moderatora. Lista modeli pochodzi z lokalnej Ollama.
- Modele działają sekwencyjnie. Ustawiono limit `num_predict` i timeout, a nieudana runda nie blokuje pozostałych agentów.
- Qwen3.5 zawsze otrzymuje `think=True`, także przy niepełnych lub sprzecznych metadanych `/api/show`; pozostałe modele dostają parametr tylko po potwierdzeniu obsługi.
- Naprawiono brak importu `save_text_with_backup`, który powodował błędy zapisu `write_project_file(s)`.
- Naprawiono odczyt `.gitignore`, `.gitattributes` i innych znanych plików tekstowych bez rozszerzeń.

## Testy po aktualizacji
1. Otwórz `Burzę mózgów`, wybierz 2–4 uczestników i przypisz osobne modele, np. Qwen3.5 9B, Coder 7B i inny zainstalowany model.
2. Wybierz model Moderatora i rozpocznij dyskusję. Sprawdź, czy czat pokazuje nazwę faktycznie użytego modelu.
3. Jeśli Coder 7B nie odpowie w limicie, powinien otrzymać status nieudanej rundy, a dyskusja przejść do następnego uczestnika.
4. W zwykłym czacie wybierz `Koduj` i poproś o stworzenie projektu z `.gitignore`; sprawdź, czy wszystkie pliki zapisują się bez `save_text_with_backup is not defined`.
5. Poproś agenta o odczyt `.gitignore`; plik powinien zostać rozpoznany jako tekstowy.
6. Sprawdź status Thinking: Qwen3.5 powinien otrzymać `think=True`, a model bez obsługi parametru nie powinien dostać pola `think`.

Aktualizacja nie usuwa pamięci projektów, historii rozmów, backupów, ustawień ani istniejących projektów.

## Nowa opcja burzy mózgów
- Wybierz `1 · analiza` dla szybszej dyskusji albo `2 · polemika`, aby każdy uczestnik wrócił w drugiej turze do wszystkich argumentów.
- Modele nadal działają sekwencyjnie. Druga runda zwiększa liczbę wywołań i czas pracy.
- Po timeoutcie Coder 7B aplikacja przerywa strumień i podejmuje próbę rozładowania modelu.
