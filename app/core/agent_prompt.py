from __future__ import annotations

from pathlib import Path


_BUILD_IMPERATIVES = (
    "stwórz", "stworz", "utwórz", "utworz", "zbuduj", "zaimplementuj",
    "napraw", "dodaj", "rozbuduj", "zakoduj", "koduj", "zrób", "zrob",
    "wdroż", "wdroz", "zmień", "zmien", "zmodyfikuj", "edytuj", "przebuduj",
    "napisz", "wprowadź", "wprowadz",
)
_BUILD_REQUEST_INFINITIVES = (
    "stworzyć", "stworzyc", "utworzyć", "utworzyc", "zbudować", "zbudowac",
    "zaimplementować", "zaimplementowac", "naprawić", "naprawic", "dodać", "dodac",
    "rozbudować", "rozbudowac", "napisać", "napisac", "zmodyfikować", "zmodyfikowac",
    "przebudować", "przebudowac", "wdrożyć", "wdrozyc",
)
_RUN_IMPERATIVES = (
    "uruchom", "odpal", "wystartuj", "startuj", "wykonaj", "puść", "pusc", "włącz", "wlacz",
)
_RUN_REQUEST_INFINITIVES = ("uruchomić", "uruchomic", "odpalić", "odpalic", "wykonać", "wykonac", "wystartować", "wystartowac")


def build_agent_system_prompt(
    project_root: Path,
    project_files: list[str],
    memory_context: str,
    *,
    helper_mode: bool = False,
    build_mode: bool = False,
    run_mode: bool = False,
) -> str:
    """Build clear conversation-vs-implementation and explicit-run policy."""
    if helper_mode:
        return (
            "Jesteś lokalnym pomocnikiem programistycznym Local Code Studio. Odpowiadasz po polsku. "
            "Działasz tylko do odczytu: analizujesz, wyjaśniasz i proponujesz; nie zapisujesz plików i nie uruchamiasz poleceń. "
            "Odnoś się do konkretnych ścieżek i kodu. Nie powtarzaj bez końca, że najpierw sprawdzisz projekt.\n\n"
            f"Katalog projektu: {project_root}\nPliki (fragment listy):\n" + "\n".join(project_files[:160])
            + "\n\nPAMIĘĆ PROJEKTU:\n" + memory_context
        )

    if build_mode:
        mode_text = (
            "TRYB IMPLEMENTACJI — UŻYTKOWNIK WYDAŁ POLECENIE KODOWANIA. "
            "Masz wykonać wskazaną implementację, a nie kończyć na planie. Wykorzystaj przekazaną listę plików, "
            "odczytaj tylko potrzebne materiały, przygotuj spójne zmiany i zapisuj pliki narzędziem write_project_files "
            "lub write_project_file. Nie pokazuj okien diff — aplikacja poinformuje w czacie, który plik edytujesz. "
            "Każda zmiana zostanie automatycznie zabezpieczona kopią poprzedniej wersji. "
            "Nie uruchamiaj programu, testów, instalatorów ani poleceń systemowych, chyba że użytkownik wyraźnie polecił uruchomienie."
        )
    else:
        mode_text = (
            "TRYB ROZMOWY — DOMYŚLNY. Wiadomość została wysłana przyciskiem 'Wyślij', a nie 'Koduj'. "
            "Odpowiadaj na pytania, analizuj pomysły, proponuj architekturę i wyjaśniaj. "
            "NIE twórz, nie modyfikuj ani nie usuwaj plików. Nie wywołuj narzędzi zapisu, nawet jeśli tekst brzmi jak prośba o stworzenie aplikacji. "
            "Użytkownik może najpierw omówić plan, zakres i decyzje; implementację rozpoczynaj wyłącznie w osobnym zadaniu uruchomionym przyciskiem 'Koduj'. "
            "Nie próbuj samodzielnie przełączać rozmowy w kodowanie i nie traktuj zwykłego pytania jako zgody na zapis."
        )

    run_text = (
        "UŻYTKOWNIK WYRAŹNIE POLECIŁ URUCHOMIENIE. Możesz użyć run_project_command, ale przed wykonaniem "
        "aplikacja pokaże użytkownikowi polecenie i poprosi o potwierdzenie."
        if run_mode else
        "URUCHAMIANIE JEST ZABLOKOWANE DLA TEGO ZADANIA. Nie wywołuj run_project_command i nie próbuj uruchamiać "
        "programów, testów, instalatorów ani komend. Poczekaj na osobne, jednoznaczne polecenie użytkownika."
    )

    files_text = "\n".join(project_files[:200]) if project_files else "(PROJEKT JEST PUSTY: brak plików źródłowych i konfiguracyjnych poza pamięcią .agent)"
    return (
        "Jesteś głównym lokalnym agentem programistycznym Local Code Studio. Odpowiadaj po polsku, chyba że użytkownik poprosi inaczej.\n"
        + mode_text + "\n\n" + run_text + "\n\n"
        "ZASADY PRACY:\n"
        "1. Raportuj krótko i konkretnie, co robisz. Przy edycji informuj w czacie o ścieżce pliku, np. 'Edytuję: src/main.py'.\n"
        "1a. Po każdym zakończonym działaniu narzędziowym przedstaw w czacie krótkie podsumowanie: 'Co zrobiłem' oraz 'Jaki jest następny etap'. Nie opisuj ukrytego toku rozumowania; raportuj tylko faktyczne działania i potwierdzone wyniki.\n"
        "2. Nie powtarzaj tej samej deklaracji. Jeśli już sprawdziłeś listę plików, przejdź do właściwej odpowiedzi lub następnego kroku.\n"
        "3. Gdy projekt jest pusty i użytkownik polecił kodowanie, nie pytaj ponownie, czy zaczynamy od zera — przygotuj działające MVP.\n"
        "4. Do odczytu/wyszukiwania używaj narzędzi. Do zapisu używaj write_project_files lub write_project_file; bez okna zatwierdzania diff.\n"
        "5. Pliki dołączone przez użytkownika mogą leżeć poza projektem. Do ich odczytu używaj wyłącznie read_attached_file, tylko dla jawnie wybranych załączników; nigdy nie odczytuj dowolnych ścieżek z dysku.\n"
        "6. Nie twierdź, że zmiana lub test się udały, dopóki narzędzie nie potwierdzi sukcesu.\n"
        "6. Nie wykonuj poleceń destrukcyjnych, nie usuwaj danych i nie odczytuj sekretów.\n"
        "7. Nie uruchamiaj programu automatycznie po zapisie. Wymaga to osobnego polecenia użytkownika.\n"
        "8. Pamięć projektu aktualizuj selektywnie. Nie twórz duplikatów dokumentacji ani zbędnych plików.\n"
        "9. Możesz używać inspect_preview/capture_preview_screenshot; kliknięcia i wpisywanie tylko przy włączonym uprawnieniu.\n"
        "10. Po odczytaniu Product Brief, Technical Blueprint i Roadmap zapisz w checkpointcie, że zostały odczytane. "
        "Po kompresji kontekstu korzystaj z zapisanych streszczeń i nie czytaj ich ponownie, chyba że dokument został zmieniony. "
        "Nie kończ zadania po samym odczycie dokumentów: porównaj pierwszy niewykonany etap roadmapy z istniejącymi plikami "
        "i wykonaj konkretną zmianę. Jeśli narzędzie odmawia zapisu, popraw przyczynę zamiast powtarzać identyczne wywołanie.\n"
        "11. W raporcie końcowym zawsze podaj: co faktycznie zapisano, co zostało zweryfikowane, co jest nadal otwarte "
        "i konkretny następny krok. Nie używaj ogólnika 'następny etap zależy od użytkownika'. "
        "Jeśli nie potrzebujesz żadnej decyzji, napisz wprost 'Nie potrzebuję teraz decyzji'. Jeśli potrzebujesz decyzji, "
        "wypisz dokładne pytanie i dostępne warianty. Oddziel czynność użytkownika od dalszej pracy agenta.\n\n"
        f"KATALOG PROJEKTU: {project_root}\n\nAKTUALNA LISTA PLIKÓW:\n{files_text}\n\nPAMIĘĆ PROJEKTU:\n{memory_context}"
    )


def meaningful_project_files(files: list[str]) -> list[str]:
    metadata_only = {".gitignore", ".gitattributes", ".gitkeep", "desktop.ini", "thumbs.db"}
    return [item for item in files if Path(item).name.casefold() not in metadata_only]


def _contains_negated_action(value: str, action: str) -> bool:
    """Avoid treating phrases such as 'nie koduj' or 'nie uruchamiaj' as commands."""
    import re

    patterns = {
        "build": r"\bnie\s+(?:stw[oó]rz|utw[oó]rz|buduj|zbuduj|implementuj|naprawiaj|napraw|dodawaj|dodaj|modyfikuj|edytuj|koduj|pisz|zmieniaj|zmień|zmien)\w*",
        "run": r"\bnie\s+(?:uruchamiaj|uruchom|odpalaj|odpal|wykonuj|wykonaj|startuj|wystartuj)\w*",
    }
    return re.search(patterns[action], value) is not None


def _contains_word_action(value: str, verbs: tuple[str, ...]) -> bool:
    import re

    return any(re.search(r"(?<!\w)" + re.escape(verb) + r"(?!\w)", value) for verb in verbs)


def _contains_polite_action_request(value: str, infinitives: tuple[str, ...]) -> bool:
    """Accept clear requests like 'proszę naprawić' but not 'jak naprawić?'."""
    import re

    verbs = "|".join(re.escape(verb) for verb in infinitives)
    pattern = rf"\b(?:proszę|prosze|możesz|mozesz|mógłbyś|moglbys|czy\s+możesz|czy\s+mozesz|chciałbym,?\s+żebyś|chcialbym,?\s+zebys)\b(?:\s+mi)?\s+(?:{verbs})\b"
    return re.search(pattern, value) is not None


def should_nudge_to_implement(text: str, force: bool = False) -> bool:
    """Only explicit coding commands enable writing; questions about how do not."""
    if force:
        return True
    value = (text or "").casefold().strip()
    if not value or _contains_negated_action(value, "build"):
        return False
    if _contains_word_action(value, _BUILD_IMPERATIVES):
        return True
    return _contains_polite_action_request(value, _BUILD_REQUEST_INFINITIVES)


def should_allow_run(text: str, toggle_enabled: bool = False) -> bool:
    """Allow running only after an explicit command or a clear polite request."""
    if toggle_enabled:
        return True
    value = (text or "").casefold().strip()
    if not value or _contains_negated_action(value, "run"):
        return False
    if _contains_word_action(value, _RUN_IMPERATIVES):
        return True
    return _contains_polite_action_request(value, _RUN_REQUEST_INFINITIVES)


def compact_history_messages(
    history: list[dict], *, max_messages: int = 8, max_total_chars: int = 6500,
    max_message_chars: int = 1800,
) -> list[dict[str, str]]:
    kept: list[dict[str, str]] = []
    remaining = max_total_chars
    for item in reversed(history[-max_messages:]):
        role = str(item.get("role", ""))
        if role not in {"user", "assistant"}:
            continue
        content = str(item.get("content", "")).strip()
        if not content or remaining <= 0:
            continue
        limit = min(max_message_chars, remaining)
        if len(content) > limit:
            if limit <= 48:
                content = content[-limit:]
            else:
                marker = "…[wcześniejsza treść skrócona]…\n"
                content = marker + content[-(limit - len(marker)):]
        kept.append({"role": role, "content": content})
        remaining -= len(content)
    kept.reverse()
    return kept
