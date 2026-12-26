# Aktualizacja Local Code Studio do 0.2.0

1. Zamknij aplikację Local Code Studio.
2. Zrób kopię folderu `N:\Local_Code_Studio` albo przynajmniej `data\` i własnych projektów.
3. Rozpakuj zawartość ZIP bezpośrednio do `N:\Local_Code_Studio` (archiwum ma pliki na poziomie głównym). Zgódź się na nadpisanie istniejących plików.
4. Nie usuwaj `.venv`, `data\settings.json`, `data\logs` ani folderów projektów.
5. W PowerShellu:

   ```powershell
   cd N:\Local_Code_Studio
   .\SETUP.bat
   .\START.bat
   ```

6. Po uruchomieniu sprawdź proporcje kolumn. Przeciągaj pionowe uchwyty pomiędzy edytorem, czatem i podglądem. Uchwyty pomiędzy drzewem plików i edytorem regulują ich wysokość. Proporcje zapamiętują się przy zamknięciu programu.
7. Logi znajdziesz po prawej stronie w zakładce `Logi`.

Aktualizacja nie kasuje istniejących projektów ani pamięci `.agent`. Jeśli folder aplikacji ma niestandardową nazwę albo znajduje się na innym dysku, użyj własnej ścieżki zamiast `N:\Local_Code_Studio`.
