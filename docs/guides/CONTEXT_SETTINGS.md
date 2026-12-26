# Jak ustawiać context w Local Code Studio

Context to limit tokenów przekazywanych modelowi w pojedynczym wywołaniu. Obejmuje instrukcje systemowe, pamięć projektu, historię rozmowy, bieżące polecenie, treść załączników oraz wyniki narzędzi. Nie jest to łączny licznik zużytych tokenów.

## Zalecenia dla RTX 2080 Ti 11 GB VRAM / 16 GB RAM

| num_ctx | Zastosowanie |
|---:|---|
| 8192 | Domyślnie; większość codziennych zadań, małe/średnie pliki |
| 12288 | Większa liczba plików lub dłuższa rozmowa, jeżeli pamięć pozostaje dostępna |
| 16384 | Trudniejsze zadania wieloplikowe; sprawdź temperaturę, RAM/VRAM i szybkość |
| 32768+ | Nie zalecam jako standardu na obecnym komputerze; może powodować offload do RAM i mocno obniżyć szybkość |

## Jak dobrać ustawienie

1. Zacznij od 8192.
2. Uruchom `ollama ps` w PowerShell i sprawdź, czy model mieści się w GPU, czy część jest na CPU oraz jaki context jest aktywny.
3. Wykonaj typowe zadanie w Local Code Studio i obserwuj CPU, RAM, GPU/VRAM.
4. Jeśli agent regularnie zgłasza zbyt mały kontekst, zwiększ do 12288. Nie zwiększaj context tylko dlatego, że model deklaruje duże okno.
5. Po zmianie wartości rozpocznij nowe zadanie; limit jest przekazywany w ustawieniach `num_ctx` przy wywołaniu Ollama.

## Zamiast wielkiego context

- Wskaż agentowi plik wejściowy lub moduł, który ma analizować.
- Pozwól mu używać `search_project_text` i `read_project_file`.
- Dziel duże refaktoryzacje na logiczne etapy.
- Trzymaj trwałe decyzje i stan w `.agent/`.
- Unikaj dołączania całych katalogów, logów i plików binarnych.
- Pomocnik konwersacyjny jest ograniczany do 4096 tokenów, a burza mózgów korzysta z kontrolowanego, skróconego kontekstu.

## Przykładowe ustawienia startowe

- Model główny: `qwen3.5:9b`.
- Model pomocniczy: `qwen3.5:4b` (opcjonalny).
- Context głównego modelu: `8192`.
- Context pomocniczego: `4096` (w kodzie ograniczony dla tej ścieżki).
- `keep_alive`: `5m` dla codziennej pracy; `0` jeśli najważniejsze jest zwalnianie VRAM po każdym zapytaniu.
- Thinking: nie ustawiasz go ręcznie. Local Code Studio sprawdza możliwości każdego modelu przez Ollama `/api/show`. Qwen3.5 dostaje `think=true` także wtedy, gdy metadane nie są dostępne, także przy niepełnych lub sprzecznych metadanych `/api/show` — dla tej rodziny wymuszamy `think=true`. Pozostałe modele dostają parametr wyłącznie przy potwierdzonym wsparciu; Coder 7B bez Thinking nie otrzymuje pola `think`.

Wartość `num_ctx` jest limitem kontekstu, a nie ilością tokenów, którą każde zapytanie automatycznie zużywa.


## Warsztat projektowania aplikacji — długość odpowiedzi i timeout (aktualne ustawienia 0.10.0–0.12.0)

Local Code Studio nie ustawia `num_predict` podczas burzy mózgów. Aplikacja nie narzuca zatem liczby tokenów na wypowiedź i nie obcina budżetu Thinking. Długość odpowiedzi dobiera Ollama/model zgodnie z własnymi ustawieniami. Jest to niezależne od `num_ctx`, które nadal ogranicza całkowity kontekst wejściowy.

Pozostaje wyłącznie ochrona czasowa, aby nie pozostawiać GPU zajętego przez strumień, który przestał odpowiadać. W wersji 0.10.0 wszystkie całkowite okna odpowiedzi wydłużono o 60 sekund względem 0.9.4. Limity bezczynności strumienia pozostają bez zmian:

| Rodzina modelu | Rola | Maksymalny czas | Bezczynność strumienia |
|---|---|---:|---:|
| Qwen3.5 | Uczestnik | 225 s | 45 s |
| Qwen3.5 | Product Owner / końcowe podsumowanie | 210 s | 45 s |
| Coder (Qwen2.5-Coder, CodeLlama, StarCoder) | Uczestnik | 135 s | 28 s |
| Coder (Qwen2.5-Coder, CodeLlama, StarCoder) | Product Owner / końcowe podsumowanie | 115 s | 22 s |
| Pozostałe modele | Uczestnik | 155 s | 35 s |
| Pozostałe modele | Product Owner / końcowe podsumowanie | 130 s | 28 s |

Jeżeli model nadal generuje Thinking albo treść, strumień jest aktywny i limit bezczynności nie powinien się uruchomić. Limit całkowity pozostaje końcowym zabezpieczeniem. Nie jest to limit tokenów i nie wysyła się go do Ollama jako `num_predict`. W 0.10.0 warsztat jest opcjonalnym procesem projektowania aplikacji z trzema rolami i czterema etapami; Product Owner używa modelu wybranego dla Agenta 1.


## Dokumenty warsztatu projektowego (0.10.1)

Po zakończeniu warsztatu pamięć projektu zawiera trzy osobne dokumenty: `PRODUCT_BRIEF.md`, `TECHNICAL_BLUEPRINT.md` i `MVP_ROADMAP.md`. Główny agent dołącza skróty wszystkich trzech do pamięci kontekstu (do 5600 znaków) i ma odczytać pełną treść plików przed implementacją. Nie ma potrzeby ręcznie wklejać tych dokumentów do czatu. Jeżeli projekt jest duży lub kontekst głównego agenta jest już zajęty historią, agent powinien korzystać z `read_project_file`, aby odczytywać pełne dokumenty etapami.


## Automatyczna kontynuacja po zapełnieniu kontekstu (aktualne w 0.12.0)

Główny agent przed kolejnym wywołaniem obserwuje zużycie promptu. Po osiągnięciu około 75% ustawionego `num_ctx` kompresuje historię i zachowuje w checkpointcie: pierwotny cel, potwierdzone działania, zapisane pliki, ostatni wynik i następny etap. Jeśli Ollama zwróci błąd przepełnienia kontekstu, agent ponawia wywołanie po mocniejszym skróceniu historii. Maksymalnie wykonuje 10 etapów kompresji w jednym przebiegu; jeśli nadal nie może kontynuować, zapisuje stan `paused` i pokazuje komunikat „ZADANIE WSTRZYMANE — POSTĘP ZAPISANY”.

Aby wznowić: kliknij **Koduj** bez wpisywania tekstu. Aplikacja odczyta `.agent/ACTIVE_TASK.json` i przekaże głównemu agentowi pierwotny cel oraz kolejny niewykonany krok. Nie należy ręcznie kopiować całej historii do promptu.

`Koduj` bez tekstu działa także po zwykłej rozmowie, jeśli istnieje historia z uzgodnionym poleceniem, po warsztacie (czyta trzy dokumenty `.agent/`) albo po zapisanym dzienniku zadania. Jeśli projekt nie ma historii, dokumentów ani checkpointu, aplikacja poprosi o opisanie zadania.


## Audytor i odczyt dokumentów (0.12.0)

Audytor korzysta z osobnego czatu i własnej historii, ale otrzymuje także skrócony kontekst głównego agenta, pomocnika i warsztatu. Działa tylko do odczytu. Może odczytywać dokumenty w otwartym projekcie i jawnie załączone pliki spoza projektu.

Obsługiwane ekstrakcje dokumentów: PDF, DOCX/DOCM, XLS/XLSX/XLSM, PPTX/PPTM, ODT/ODS/ODP, EPUB, RTF, ZIP i schemat SQLite. Ekstrakcja ma limity rozmiaru/stron/wierszy, aby nie wypełniać nadmiernie kontekstu. Obrazy z projektu należy dodać przez `＋ Pliki`, aby mogły trafić do modelu vision. Skanowane PDF bez warstwy tekstowej nie mają OCR.

Kontrola składni Audytora używa parserów tam, gdzie są dostępne. Dla C#, JavaScript, C++, Rust itp. sam odczyt tekstu nie jest kompilacją; Audytor musi jawnie zaznaczyć potrzebę kompilatora lub narzędzia statycznego.
