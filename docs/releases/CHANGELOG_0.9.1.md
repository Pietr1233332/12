# Local Code Studio 0.9.1

## Zmiana limitów w burzy mózgów
- Usunięto specjalnie obniżone limity dla modeli Coder, w tym `qwen2.5-coder:7b`.
- Coder 7B otrzymuje teraz standardowy budżet jak pozostałe modele niewymagające dodatkowego miejsca na Thinking: 620 tokenów, 95 s czasu całkowitego i 35 s bezczynności dla uczestnika; 440 tokenów, 70 s i 28 s dla moderatora.
- Zachowano większy budżet dla Qwen3.5, ponieważ tokeny Thinking zużywają limit `num_predict`: 1600 tokenów dla uczestnika i 1100 dla moderatora.
- Pozostawiono wspólne timeouty jako zabezpieczenie przed bezterminowym oczekiwaniem. Nie ma już dodatkowego ograniczenia wyłącznie dla 7B.
