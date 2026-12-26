# CHANGELOG — Local Code Studio 0.9.0

## Burza mózgów
- Dodano osobny wybór modelu dla Architekta, Krytyka, Inżyniera i Projektanta UX/platform.
- Dodano osobny wybór modelu Moderatora.
- Lista modeli pochodzi z lokalnej instancji Ollama; brakujące modele są walidowane przed startem.
- Dyskusja pozostaje sekwencyjna i przypisana do kontekstu tego samego projektu.
- Błąd/timeout jednego uczestnika nie blokuje pozostałych. Moderator ma awaryjne podsumowanie.
- Dodano limit tokenów i timeout per runda, aby przerwać zawieszone generowanie i zwolnić GPU.
- Dodano opcjonalną drugą rundę polemiki: uczestnicy ponownie odpowiadają na całą dotychczasową dyskusję i mogą zmienić rekomendację.

## Thinking
- Qwen3.5 zawsze otrzymuje `think=True`, również gdy `/api/show` zwraca niepełne lub sprzeczne metadane. Pozostałe modele dostają Thinking wyłącznie po potwierdzeniu obsługi.
- Inne modele dostają Thinking wyłącznie wtedy, gdy Ollama deklaruje obsługę.
- Dodano ograniczone raportowanie postępu Thinking bez wyświetlania treści ukrytego rozumowania.
- Zwiększono budżet `num_predict` Qwen3.5, aby Thinking nie zabierał całego limitu odpowiedzi.

## Naprawy agenta
- Naprawiono brak importu `save_text_with_backup`, który blokował zapisy plików.
- Naprawiono odczyt `.gitignore` i innych jawnie rozpoznanych dotfiles bez rozszerzenia.
- Zachowano blokowanie `.env`, kluczy, certyfikatów i plików sekretów.

## Jakość
- Dodano testy przypisania modeli, fallbacku Thinking Qwen3.5, limitów generowania i dotfiles.
- 84 testy jednostkowe zaliczone w środowisku roboczym; compileall bez błędów.

## Dodatkowe usprawnienia 0.9.0
- Burza mózgów ma opcjonalną drugą rundę polemiki. Każdy agent wraca do argumentów wszystkich poprzedników i może zaktualizować rekomendację.
- Po timeoutcie, błędzie lub anulowaniu rundy wykonywana jest krótka próba rozładowania danego modelu przez Ollama, aby ograniczyć pozostawanie procesu na GPU.
- Model Coder ma krótsze limity: 384 tokeny / 60 s / 18 s bezczynności (moderator: 288 / 45 s / 15 s).
- Ustawienie liczby rund jest zapamiętywane w ustawieniach aplikacji.
