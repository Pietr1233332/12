# Local Code Studio 0.10.0 — lista zmian

## Warsztat projektowania aplikacji (zamiast ogólnej burzy mózgów)

- Osobny czat „Burza mózgów” został przebudowany na opcjonalny warsztat produktowy z dokładnie trzema rolami:
  1. Agent 1 — Moderator / Product Owner: definiuje problem, użytkownika, cel, ograniczenia, założenia i pytania otwarte. Na początku nie ocenia pomysłów.
  2. Agent 2 — Eksplorator / Kreatywny Researcher: proponuje warianty, funkcje, persony, user journey i alternatywy. Na etapie kreatywnym nie blokuje pomysłów krytyką.
  3. Agent 3 — Krytyk / Feasibility & Prototyper: dopiero po eksploracji sprawdza wykonalność, ryzyka, złożoność, koszty oraz szkicuje MVP, API i UI.
- Agent 1 wraca w etapie czwartym, używając tego samego wybranego modelu, wybiera 2–3 kierunki i zapisuje końcowy Product Brief.
- Model można wybrać osobno dla każdej z trzech ról. Usunięto niepasujące do warsztatu ustawienia 2–4 uczestników oraz 1/2 rund polemiki.
- Modele działają sekwencyjnie, aby ograniczyć jednoczesne zajęcie VRAM.
- Warsztat jest opcjonalny i nie ma narzędzi zapisu kodu ani uruchamiania projektu.

## Product Brief i przekazanie do implementacji

- Wynik warsztatu jest zapisywany jako `.agent/PRODUCT_BRIEF.md`.
- Brief zawiera problem, użytkownika, ograniczenia, 2–3 kierunki, rekomendowane MVP, zakres IN/OUT, user journey, UI, szkic architektury/API, ryzyka, kryteria akceptacji i etapy implementacji.
- `PRODUCT_BRIEF.md` jest priorytetowo dołączany do pamięci projektu, aby główny agent mógł go wykorzystać przy następnym zadaniu.
- Po warsztacie pojawia się przycisk „Przekaż brief do Agenta”. Wstawia on polecenie do głównego czatu, ale nie uruchamia kodowania. Implementacja zaczyna się dopiero po kliknięciu „Koduj”.
- Zwykła rozmowa i bezpośrednie kodowanie bez warsztatu nadal działają.

## Czas odpowiedzi modeli

Wszystkie poprzednie całkowite okna odpowiedzi z 0.9.4 wydłużono o 60 sekund. Nie przywrócono limitów `num_predict` — długość wyjścia nadal wybiera Ollama.

| Rodzina modelu | Uczestnik | Product Owner / podsumowanie |
|---|---:|---:|
| Qwen3.5 | 225 s | 210 s |
| Modele Coder | 135 s | 115 s |
| Pozostałe modele | 155 s | 130 s |

Limity bezczynności strumienia pozostają bez zmian, ponieważ wykrywają zatrzymany strumień, a nie długie, ale aktywne Thinking:
- Qwen3.5: 45 s;
- Coder: 28 s dla uczestnika, 22 s dla podsumowania;
- pozostałe: 35 s dla uczestnika, 28 s dla podsumowania.

Maksymalny timeout workera: 360 s; okno przekazywane z UI: 300 s. Faktyczny limit jest dobierany według modelu i roli.

## Zachowane funkcje

- Thinking wykrywany osobno dla każdego modelu; Qwen3.5 ma Thinking włączony, modele bez wsparcia nie otrzymują parametru `think`.
- Wysyłanie rozmowy, kodowanie przez osobny przycisk i uruchamianie po osobnym poleceniu pozostały rozdzielone.
- Burza mózgów nie uruchamia implementacji.
- Wybór modeli Ollama i sekwencyjne działanie agentów pozostały.
- Osobny czat pomocnika pozostaje rozmową dwóch modeli, niezależną od warsztatu produktu.

## Testy

- 91 testów jednostkowych zaliczonych.
- `python -m compileall -q app tests` — bez błędów składni.
- Test zapisu Product Brief i jego priorytetu w kontekście projektu.
- Testy czterech etapów i ich kolejności.
- Testy timeoutów, braku `num_predict` i przypisań modeli.
- GUI PySide6 i rzeczywista instancja Ollama wymagają testu na Windows użytkownika.
