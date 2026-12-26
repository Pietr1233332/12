# Aktualizacja Local Code Studio do 0.5.0

## Co dodaje 0.5.0

1. `Burza mózgów` w czacie — widoczna dyskusja 2–4 lokalnych agentów.
2. Role uczestników: Architekt, Krytyk, Inżynier oraz opcjonalnie Projektant UX/platform.
3. Każdy kolejny agent czyta poprzednie wypowiedzi i odpowiada bezpośrednio na ich argumenty.
4. Moderator tworzy końcowy wniosek: zgody, rozbieżności, możliwości, ryzyka i rekomendowany plan.
5. Rozwijany w czacie panel `Co robił agent?` z dziennikiem działania.
6. Zapisywanie przebiegu brainstormu i aktywności w `.agent/tasks/` oraz odtworzenie ostatniego dziennika po otwarciu projektu.
7. Bezpieczna funkcja `Projekt → Wyczyść projekt i zacznij od nowa…`.

## Instalacja na istniejącej kopii

1. Zamknij Local Code Studio.
2. Zalecane: skopiuj folder `N:\Local_Code_Studio` jako backup instalacji.
3. Rozpakuj cały ZIP 0.5.0 do folderu aplikacji i zezwól na nadpisanie plików programu.
4. Zachowaj `.venv`, `data`, ustawienia i katalogi projektów.
5. Nie trzeba pobierać nowego modelu ani dodawać nowych bibliotek. Wersja korzysta z istniejących zależności 0.4.
6. Uruchom:

```powershell
cd N:\Local_Code_Studio
.\SETUP.bat
.\START.bat
```

Możesz również uruchomić `START.bat` bez SETUP, jeżeli środowisko `.venv` jest już aktualne.

## Pierwszy test po aktualizacji

1. Otwórz projekt i wpisz w czacie przykładowy pomysł: „Chcę dodać moduł synchronizacji danych. Zaproponuj architekturę i możliwe rozwiązania”.
2. Wybierz `3` w polu `Agenci` i naciśnij `Burza mózgów`.
3. Obserwuj, czy w czacie pojawiają się osobne wypowiedzi Architekta, Krytyka, Inżyniera i Moderatora.
4. Sprawdź, czy kolejni uczestnicy odnoszą się do poprzednich argumentów, a nie powtarzają niezależne raporty.
5. Rozwiń `Co robił agent?`, aby zobaczyć przebieg zadania.
6. Zamknij i ponownie otwórz projekt; ostatni dziennik aktywności oraz rozmowa powinny pozostać dostępne.
7. W menu `Projekt` sprawdź opcję czyszczenia. Domyślnie pozostaw `Usuń również pliki źródłowe…` wyłączone. Przetestuj reset na kopii/małym projekcie.

## Jak działa burza mózgów i obciążenie sprzętu

- Domyślnie biorą udział 3 role; można wybrać 2 lub 4.
- Uczestnicy pracują kolejno, nie równolegle. Modele są przełączane między `main_model` i `helper_model`; każde żądanie używa `keep_alive=0`. Jeżeli pomocniczy model nie jest zainstalowany, role pomocnicze automatycznie użyją modelu głównego.
- Ostatnie fragmenty rozmowy i wybrane pliki są dołączane do ograniczonego kontekstu. Całe repozytorium i katalogi `.venv`, `node_modules`, modele i cache nie są wysyłane do modelu.
- Liczniki tokenów obejmują każdego uczestnika oraz moderatora.
- Gdy model pomocniczy nie jest pobrany, aplikacja przełączy role pomocnicze na model główny. Jeżeli model jest widoczny, ale samo wywołanie Ollama zakończy się błędem (np. model odrzuci żądanie), dyskusja zatrzyma się; częściowe wypowiedzi zostaną w czacie i zapisane w pamięci z sufiksem `_brainstorm_partial.json`.

## Funkcja czyszczenia projektu

W `Projekt → Wyczyść projekt i zacznij od nowa…`:

- Backup przed resetem jest domyślnie włączony i trafia do `.agent/backups/manual/`.
- Rozmowy główna i pomocnika, pliki pamięci AI, zadania, logi aktywności, indeks oraz projektowe tokeny są czyszczone.
- Pliki źródłowe pozostają nietknięte, o ile nie zaznaczysz osobnej opcji usuwania.
- Przy usuwaniu kodu zachowywane są `.venv`, `venv`, `env`, `node_modules`, `.git` oraz `.agent/backups`.
- Globalne statystyki tokenów Local Code Studio nie są resetowane.
- Operacja wymaga wpisania dokładnego słowa `WYCZYŚĆ`.

## Testy

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

W pakiecie zaliczone zostało 18 testów automatycznych. W tym środowisku nie było PySide6, więc nie uruchomiono natywnego GUI ani prawdziwego Ollama. Po aktualizacji należy wykonać test ręczny opisany wyżej.
