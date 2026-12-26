# Aktualizacja Local Code Studio 0.10.0

## Sposób instalacji

1. Zamknij Local Code Studio.
2. Rozpakuj `Local_Code_Studio_0.10.0.zip`.
3. Otwórz folder `Local_Code_Studio_0.10.0` z archiwum.
4. Skopiuj jego zawartość do obecnego katalogu instalacji, np. `N:\Local_Code_Studio`, zezwalając na nadpisanie plików.
5. Zachowaj istniejące `.venv`, `data` i katalogi projektów. Aktualizacja nie wymaga usuwania ani ponownego pobierania modeli.
6. Uruchom:

```powershell
cd N:\Local_Code_Studio
.\SETUP.bat
.\START.bat
```

`SETUP.bat` może sprawdzić/zainstalować wymagane zależności w istniejącym `.venv`. Nie kasuje folderów projektów ani danych ustawień.

## Co sprawdzić po aktualizacji

1. Otwórz projekt i zakładkę „Burza mózgów”.
2. Wybierz model osobno dla Product Ownera, Researchera i Prototypera.
3. Wpisz pomysł na aplikację i rozpocznij warsztat.
4. Sprawdź, czy kolejno pojawiają się cztery wypowiedzi: Product Owner (problem i ograniczenia), Researcher (pomysły), Prototyper (wykonalność/MVP/API/UI), Product Owner (wybór kierunków i brief).
5. Sprawdź plik `.agent/PRODUCT_BRIEF.md`.
6. Kliknij „Przekaż brief do Agenta”. Powinno to tylko wstawić polecenie do głównego czatu. Kodowanie rozpoczyna się dopiero po osobnym kliknięciu „Koduj”.
7. Sprawdź, czy główny agent widzi `PRODUCT_BRIEF.md` w kontekście projektu.

## Limity czasu

Całkowite okna odpowiedzi zostały wydłużone o 60 sekund dla wszystkich rodzin modeli. Limity bezczynności pozostały takie same. `num_predict` nadal nie jest wysyłany w warsztacie.

## Zachowane dane

Nie usuwaj:
- `.venv/`
- `data/settings.json`
- `data/usage.sqlite`
- katalogów Twoich projektów
- pamięci projektów `.agent/`

Product Brief powstaje osobno w każdym projekcie: `.agent/PRODUCT_BRIEF.md`.
