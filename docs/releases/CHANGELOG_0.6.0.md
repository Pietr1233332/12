# CHANGELOG — Local Code Studio 0.6.0

## Agent wykonawczy
- Dodano jawny system prompt dla trybu wykonawczego: agent ma przejść od rozpoznania do implementacji, a nie zatrzymywać się na planie.
- Lista plików projektu i skrócona pamięć są przekazywane w kontekście już na początku zadania.
- Dla pustego projektu agent ma od razu tworzyć MVP; nie powinien ponownie pytać, czy zaczynać od zera.
- Dodano pojedyncze przypomnienie wykonawcze, gdy model zakończy opisem bez wywołania narzędzia.
- Dodano `write_project_files` do tworzenia lub modyfikowania zestawu maksymalnie 12 plików z jednym zatwierdzeniem diff.
- Każdy zapis nadal wymaga akceptacji użytkownika; poprzednie wersje istniejących plików są kopiowane do `.agent/backups/`.
- Lepsza kontrola połączenia i dostępności modelu Ollama przed rozpoczęciem zadania.
- Poprawiono przekazanie historii narzędzi pomocnika oraz obsługę pola `thinking` w kontynuacji wywołań narzędzi.
- Postęp, nazwy narzędzi i wyniki są pokazywane bezpośrednio w czacie oraz w panelu aktywności; po odczycie/wyszukiwaniu agent zapisuje skrócone podsumowanie rezultatu.
- Historia rozmowy, lista plików i załączniki są ograniczane budżetem znaków, aby kilka długich wiadomości nie wypchnęło bieżącego polecenia z okna kontekstu.
- Rozpoznawanie próśb o wykonanie uwzględnia naturalne sformułowanie „przydała mi się aplikacja” oraz kontekst ostatnich wiadomości, ale nie wymusza implementacji przy ogólnych pytaniach o projekt.
- Odpowiedź Ollama zachowuje `done_reason`; przy `length` status wyjaśnia, że generowanie zostało ucięte.
- Naprawiono zamykanie połączeń SQLite w licznikach tokenów.

## Obsługa urządzeń
- Android/ADB: lista urządzeń, `getprop`, logcat, instalowanie APK i wysyłanie plików.
- Raspberry Pi/SSH: test połączenia i polecenia zdalne przez OpenSSH; brak przechowywania haseł.
- Arduino/ESP32: wykrywanie płytek, kompilowanie i wgrywanie przez Arduino CLI z potwierdzeniem.
- Wykrywanie portów COM przez pyserial.
- Asynchroniczne skanowanie co 7 sekund; nowy Android lub port COM wywołuje widoczną wiadomość w czacie z pytaniem o dalsze działanie.
- Stabilne identyfikatory urządzeń zapobiegają ponownemu pytaniu przy każdym skanowaniu.

## Porządek plików
- Changelogi i instrukcje aktualizacji przeniesione do `docs/releases/`.
- Dokumentacja użytkownika znajduje się w `docs/README.md`.
- Pamięć przekazania projektu znajduje się w `docs/PROJECT_HANDOFF.md`.
- Skrypty dodatkowe i pobierania modeli przeniesione do `tools/`.
- Główny katalog zachowuje tylko pliki potrzebne do instalacji, uruchamiania i strukturę aplikacji.

## Ograniczenia
- Nie wykonano testu graficznego GUI, rzeczywistej komunikacji z Ollama ani fizycznego wdrożenia na urządzeniach w środowisku przygotowawczym.
- SSH wymaga działającego OpenSSH i skonfigurowanego klucza/ssh-agent.
- Arduino/ESP32 wymaga Arduino CLI, zainstalowanego core i poprawnego FQBN.
- Monitor portu szeregowego i szczegółowy adapter esptool pozostają do dalszej rozbudowy.
- Pełny debuger z breakpointami/LSP i sterowanie aplikacjami desktopowymi pozostają poza zakresem 0.6.0.

## Weryfikacja
- 38 testów jednostkowych zaliczonych.
- Kontrola składni Pythona zakończona bez błędów.
- GUI, Ollama i fizyczne urządzenia wymagają testu na Windows użytkownika.
