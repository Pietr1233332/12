# Aktualizacja Local Code Studio 0.11.0

## Instalacja PATCH

1. Zamknij Local Code Studio.
2. Rozpakuj zawartość `Local_Code_Studio_0.11.0_PATCH.zip` bezpośrednio do folderu aplikacji, np. `N:\Local_Code_Studio`.
3. Zezwól na nadpisanie istniejących plików.
4. Nie usuwaj `.venv`, `data` ani katalogów projektów.
5. Uruchom `START.bat`.

Aktualizacja nie wymaga pobierania nowych modeli. Jeżeli SETUP zgłosi brak pakietu, uruchom `SETUP.bat`.

## Co sprawdzić

1. Wyślij zwykłą wiadomość, a następnie kliknij **Koduj** bez tekstu — agent powinien kontynuować na podstawie rozmowy lub zapisanych dokumentów.
2. Przy pracy agenta obserwuj po każdej operacji raport **CO ZROBIŁEM / NASTĘPNY ETAP**.
3. Sprawdź, czy czcionka czatu jest nieznacznie większa.
4. W pustym projekcie uruchom warsztat i oceń kompletność `TECHNICAL_BLUEPRINT.md` oraz `MVP_ROADMAP.md`.
5. Dla projektu .NET/Avalonia sprawdź odczyt i zapis `.axaml`, `.xaml` i `.csproj`.
6. Jeżeli kontekst zostanie skompresowany, agent powinien kontynuować. Jeśli konieczne będzie wstrzymanie, kliknij **Koduj** bez wpisywania tekstu — checkpoint powinien wznowić poprzednie zadanie.

## Bezpieczeństwo i zachowanie danych

- Zachowaj `.venv`, `data` i katalogi projektów.
- Przed nadpisywaniem plików projektowych agent nadal tworzy backup według ustawień projektu.
- Polecenia uruchomieniowe nadal wymagają osobnej zgody.
