# Local Code Studio 0.9.4

- Na prośbę użytkownika przywrócono dokładne limity burzy mózgów z wersji 0.8.0.
- Qwen3.5: uczestnik 1600 tokenów / 165 s / 45 s bezczynności; moderator 1100 / 150 s / 45 s.
- Coder (Qwen2.5-Coder, CodeLlama, StarCoder): uczestnik 480 / 75 s / 28 s; moderator 360 / 55 s / 22 s.
- Pozostałe modele: uczestnik 620 / 95 s / 35 s; moderator 440 / 70 s / 28 s.
- Przywrócono ceiling `BrainstormWorker.request_timeout` do 240 s, zgodnie z 0.8.0.
- Zachowano logikę Thinking i funkcje wieloagentowe z 0.9.3.
