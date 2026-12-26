# Aktualizacja Local Code Studio do 0.6.0

## Instalacja
1. Zamknij Local Code Studio.
2. Rozpakuj całe archiwum 0.6.0 do folderu aplikacji, np. `N:\Local_Code_Studio`, i zezwól na nadpisanie plików programu.
3. Zachowaj istniejący `.venv`, `data` i katalogi swoich projektów. Nie usuwaj ich.
4. W PowerShell przejdź do katalogu i uruchom `.\SETUP.bat`, następnie `.\START.bat`. W CMD użyj `SETUP.bat` i `START.bat`.

## Ważne zmiany
- Główny katalog jest ograniczony do plików uruchomieniowych i katalogów aplikacji; dokumentacja, changelogi i instrukcje wersji znajdują się w `docs/`, a skrypty pomocnicze w `tools/`.
- Tryb wykonawczy jest domyślnie zaznaczony w czacie. Agent ma realizować zadania, a nie kończyć na planie.
- Przy pustym projekcie agent powinien przygotować działające MVP i zaproponować pakiet plików.
- Zmiany wielu plików są prezentowane w jednym oknie diff; zapis następuje dopiero po zatwierdzeniu.
- Postęp i wywołania narzędzi są widoczne na czacie.
- Panel Urządzenia zawiera narzędzia Android/ADB, Raspberry Pi/SSH i Arduino/ESP32.
- Dokumentacja, changelogi i instrukcje wydań znajdują się w `docs/`, a skrypty pomocnicze w `tools/`.

## Wymagania dodatkowe dla urządzeń
- Android: zainstaluj Android SDK Platform Tools i dodaj `adb.exe` do PATH; włącz debugowanie USB i zaakceptuj klucz RSA komputera.
- Raspberry Pi: włącz OpenSSH na urządzeniu, zainstaluj/aktywuj klienta OpenSSH w Windows i skonfiguruj klucz SSH lub ssh-agent.
- Arduino/ESP32: zainstaluj Arduino CLI, dodaj do PATH, zainstaluj odpowiedni core i podaj FQBN oraz port.

## Pierwszy test agenta
Otwórz pusty folder projektu, pozostaw `Tryb wykonawczy` włączony i wpisz np.:

> Zbuduj aplikację desktopową do monitorowania CPU, GPU, RAM, temperatury i użycia dysków. Wybierz technologię i przygotuj działające MVP. Nie pytaj mnie o typowe decyzje techniczne; ja nadzoruję, a Ty tworzysz.

Oczekiwany przebieg: agent sprawdza listę plików (pusta), proponuje kilka plików MVP, pokazuje diff, czeka na zatwierdzenie i po zapisie podsumowuje wynik. Jeśli chcesz, by sam uruchomił testy, włącz `Uruchamianie: ON`; każde polecenie będzie wymagało osobnej zgody.

## Weryfikacja pakietu
- 38 testów jednostkowych zaliczonych.
- Kod Pythona przeszedł kontrolę składni.
- Test GUI, Ollama i fizycznych urządzeń należy wykonać na komputerze Windows.

## Gdy agent nadal nie wykonuje pracy
- Sprawdź w czacie, czy pojawił się komunikat o braku modelu lub błędzie połączenia.
- Sprawdź `ollama list` i `ollama ps`.
- W ustawieniach potwierdź dokładną nazwę modelu, np. `qwen3.5:9b`.
- Rozwiń `Co robił agent?`; powinny być widoczne statusy i nazwy wywołanych narzędzi.
- Zapisz log z zakładki `Logi` i przekaż go do analizy, jeśli agent nie wywołuje `write_project_files`.
