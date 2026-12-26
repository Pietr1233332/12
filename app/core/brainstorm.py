from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import time


@dataclass(frozen=True)
class BrainstormRole:
    key: str
    title: str
    focus: str


BRAINSTORM_ROLES: tuple[BrainstormRole, ...] = (
    BrainstormRole(
        "product_owner",
        "Agent 1 — Moderator / Product Owner",
        "Na początku zdefiniuj Problem + użytkownika + ograniczenia. Zbierz potrzeby, cel, kontekst użycia, ograniczenia i niewiadome. Nie oceniaj ani nie odrzucaj pomysłów na starcie. Na końcu procesu wrócisz jako Product Owner, wybierzesz 2–3 kierunki i zapiszesz decyzję oraz brief produktu.",
    ),
    BrainstormRole(
        "explorer",
        "Agent 2 — Eksplorator / Kreatywny Researcher",
        "Generuj warianty rozwiązań, analogie, scenariusze użycia, funkcje, persony, user journey i alternatywy. Na tym etapie nie oceniaj ani nie blokuj pomysłów krytyką. Wyraźnie oddzielaj inspiracje i hipotezy od sprawdzonych faktów.",
    ),
    BrainstormRole(
        "feasibility",
        "Agent 3 — Krytyk / Feasibility & Prototyper",
        "Sprawdź wykonalność dopiero po zebraniu pomysłów. Zadaj krytyczne pytania, oszacuj złożoność i koszt, wskaż ryzyka, zależności oraz niewiadome. Naszkicuj praktyczny MVP, podział komponentów, API, UI i plan prototypu. Nie przejmuj prowadzenia burzy.",
    ),
)


def select_brainstorm_roles(agent_count: int = 3) -> list[BrainstormRole]:
    """The product-design workshop always has the three requested roles."""
    return list(BRAINSTORM_ROLES)


def resolve_brainstorm_models(
    agent_count: int,
    available_models: list[str],
    main_model: str,
    helper_model: str,
    selected_models: list[str] | None = None,
    moderator_model: str | None = None,
) -> tuple[list[str], str]:
    """Resolve one installed model per product role; Agent 1 moderates and decides."""
    installed = set(available_models)
    available_helper = helper_model if helper_model in installed else main_model
    defaults = [main_model, available_helper, main_model]
    requested = list(selected_models or [])
    participants = [
        (requested[index].strip() if index < len(requested) and requested[index] else defaults[index])
        for index in range(3)
    ][:2 if int(agent_count) == 2 else 3]
    missing = [model for model in participants if model not in installed]
    if missing:
        raise ValueError("Nie zainstalowano wybranych modeli: " + ", ".join(dict.fromkeys(missing)))
    # Product Owner (Agent 1) also returns the final decision. There is no hidden
    # fourth moderator or separate model that could introduce a new perspective.
    return participants, participants[0]


def build_product_owner_kickoff_prompt(idea: str, project_context: str) -> str:
    return (
        "ETAP 1/4 — DEFINICJA PROBLEMU I RAM PROJEKTU\n"
        "Jesteś Agentem 1 — Moderatorem / Product Ownerem. Otwierasz warsztat projektowania aplikacji.\n\n"
        f"POMYSŁ UŻYTKOWNIKA:\n{idea.strip()}\n\n"
        f"KONTEKST BIEŻĄCEGO PROJEKTU:\n{project_context.strip() or 'Brak istniejącego projektu lub dodatkowego kontekstu.'}\n\n"
        "Zapisz zwięźle i neutralnie: 1) Problem do rozwiązania, 2) użytkownik / grupa docelowa, "
        "3) cel i oczekiwana wartość, 4) znane ograniczenia (sprzęt, system, budżet, czas, platforma, "
        "technologie), 5) założenia, 6) pytania otwarte. Jeśli czegoś nie wiadomo, oznacz to jako niewiadomą "
        "zamiast wymyślać odpowiedź. Na tym etapie NIE oceniaj pomysłów, NIE wybieraj technologii na sztywno "
        "i NIE odrzucaj możliwości. Twoim zadaniem jest ustawić wspólny punkt odniesienia dla dwóch kolejnych agentów."
    )


def build_creative_researcher_prompt(idea: str, project_context: str, framing: str) -> str:
    return (
        "ETAP 2/4 — EKSPLORACJA MOŻLIWOŚCI\n"
        "Jesteś Agentem 2 — Eksploratorem / Kreatywnym Researcherem. Nie jesteś krytykiem. "
        "Twoim celem jest poszerzenie przestrzeni rozwiązań, a nie wybieranie zwycięzcy.\n\n"
        f"POMYSŁ UŻYTKOWNIKA:\n{idea.strip()}\n\n"
        f"RAMY USTALONE PRZEZ PRODUCT OWNERA:\n{framing.strip()}\n\n"
        f"KONTEKST PROJEKTU:\n{project_context.strip()}\n\n"
        "Przygotuj: 1) 5–8 różnych koncepcji aplikacji/funkcji, także mniej oczywistych; "
        "2) dla każdej krótko wartość dla użytkownika; 3) 2–3 możliwe persony; 4) przykładowy user journey; "
        "5) warianty interfejsu i funkcji; 6) alternatywne podejścia lub analogie. Nie oceniaj pomysłów jako złe, "
        "nie szacuj jeszcze kosztu i nie blokuj kreatywności. Jeśli podajesz zewnętrzne rozwiązania jako inspirację, "
        "oznacz je jako inspirację, a nie wynik sprawdzonego researchu. Zakończ listą 3 najbardziej odmiennych kierunków."
    )


def build_feasibility_prototyper_prompt(
    idea: str, project_context: str, framing: str, exploration: str
) -> str:
    return (
        "ETAP 3/4 — WYKONALNOŚĆ I SZKIC PROTOTYPU\n"
        "Jesteś Agentem 3 — Krytykiem / Feasibility & Prototyperem. Teraz, po etapie kreatywnym, "
        "sprawdzasz realność rozwiązań. Nie przejmuj moderowania i nie kasuj pomysłów bez uzasadnienia.\n\n"
        f"POMYSŁ UŻYTKOWNIKA:\n{idea.strip()}\n\n"
        f"PROBLEM, UŻYTKOWNIK I OGRANICZENIA:\n{framing.strip()}\n\n"
        f"POMYSŁY EKSPLORATORA:\n{exploration.strip()}\n\n"
        f"KONTEKST PROJEKTU:\n{project_context.strip()}\n\n"
        "Przygotuj konkretny szkic aplikacji, nie ogólną listę haseł: 1) pytania krytyczne i brakujące decyzje; "
        "2) wykonalność każdego z 3 głównych kierunków; 3) ryzyka techniczne, wydajnościowe, licencyjne i integracyjne; "
        "4) przybliżony koszt/złożoność (niska/średnia/wysoka, z uzasadnieniem); 5) najprostszy sensowny MVP.\n\n"
        "SCHEMAT SYSTEMU: narysuj diagram architektury Mermaid (graph TD lub flowchart LR) pokazujący UI → logikę → "
        "usługi → repozytoria/bazę → adaptery/API/systemy zewnętrzne; opisz przepływ danych i granice komponentów. "
        "Dodaj drugi diagram sequenceDiagram dla najważniejszego scenariusza użytkownika.\n"
        "SCHEMAT UI: przygotuj tekstowy wireframe KAŻDEGO głównego ekranu (panele, menu, przyciski, pola, wykresy/listy), "
        "nawigację między ekranami, hierarchię komponentów oraz stany pusty, ładowanie, sukces i błąd wraz z komunikatami.\n\n"
        "ARCHITEKTURA TECHNICZNA: zaproponuj strukturę katalogów/drzewo plików z odpowiedzialnością każdego modułu; "
        "wypisz kluczowe klasy/usługi, model danych (pola i relacje), kontrakty API (metoda, ścieżka/funkcja, wejście, "
        "wyjście, błędy), przepływ zdarzeń oraz integracje. Dodaj obsługę błędów, logowanie, bezpieczeństwo, "
        "wydajność i sposób pakowania/wdrożenia.\n\n"
        "MVP: podziel na funkcje MUST HAVE / SHOULD HAVE / LATER, kolejność prototypowania, zależności, testy "
        "i mierzalne kryteria akceptacji. Oddziel pewniki od założeń i oznacz niezweryfikowane API/wersje jako DO WERYFIKACJI. "
        "Nie wdrażaj kodu i nie zapisuj plików."
    )


def build_product_owner_decision_prompt(idea: str, turns: list[tuple[str, str]]) -> str:
    discussion = "\n\n".join(f"[{name}]\n{text}" for name, text in turns)
    return (
        "ETAP 4/4 — DECYZJA PRODUKTOWA I TRZY DOKUMENTY WDROŻENIOWE\n"
        "Jesteś ponownie Agentem 1 — Moderatorem / Product Ownerem. Zamknij warsztat. "
        "Wykorzystaj ustalenia Agentów 2 i 3. Nie zaczynaj nowej dyskusji.\n\n"
        f"POMYSŁ UŻYTKOWNIKA:\n{idea.strip()}\n\n"
        f"DYSKUSJA I SZKICE TECHNICZNE:\n{discussion}\n\n"
        "Wybierz 2–3 sensowne kierunki, porównaj je według wartości dla użytkownika, wykonalności i złożoności, "
        "a następnie wskaż jeden rekomendowany kierunek MVP. Na podstawie całej dyskusji przygotuj TRZY ODDZIELNE, "
        "kompletne dokumenty. To nie są trzy kopie tego samego tekstu: każdy dokument ma inne przeznaczenie "
        "i musi zawierać własne, konkretne informacje.\n\n"
        "FORMAT JEST OBOWIĄZKOWY. Nie używaj bloków ``` wokół dokumentów. Zachowaj dokładnie znaczniki BEGIN/END, "
        "bo aplikacja zapisze zawartość każdego bloku do osobnego pliku. Nie dodawaj tekstu poza trzema blokami.\n\n"
        "===BEGIN PRODUCT_BRIEF===\n"
        "# PRODUCT BRIEF / Product Brief\n"
        "Sekcje: Problem; Użytkownik/persony; Cel i wartość; Ograniczenia i założenia; 2–3 rozważone kierunki; "
        "Wybrany kierunek i uzasadnienie; Zakres MVP (IN); Poza zakresem (OUT); User journey; Główne funkcje; "
        "Proponowane UI; Kryteria akceptacji; Niewiadome i decyzje wymagane od użytkownika. Dokument ma określać CO i DLA KOGO budujemy.\n"
        "===END PRODUCT_BRIEF===\n\n"
        "===BEGIN TECHNICAL_BLUEPRINT===\n"
        "# TECHNICAL BLUEPRINT / Technical Blueprint\n"
        "Sekcje obowiązkowe i konkretne: 1) cel/granice systemu; 2) rekomendowany stos technologiczny z uzasadnieniem i oznaczeniem WYBRANA/ALTERNATYWA/DO WERYFIKACJI; "
        "3) architektura warstwowa i szczegółowy przepływ danych; 4) diagram Mermaid graph TD/flowchart LR oraz sequenceDiagram dla głównego scenariusza; "
        "5) pełne drzewo plików z co najmniej 4 konkretnymi ścieżkami i odpowiedzialnością każdego pliku; 6) moduły, klasy/usługi, granice komponentów i ich kontrakty; "
        "7) model danych z polami, typami i relacjami oraz baza/pliki; 8) API i integracje z konkretnymi kontraktami wejścia/wyjścia/błędów; "
        "9) UI: osobny tekstowy wireframe każdego ekranu, nawigacja, hierarchia komponentów, pola/przyciski i stany pusty/ładowanie/sukces/błąd; 10) obsługa błędów/logowanie; "
        "11) bezpieczeństwo/uprawnienia; 12) wydajność/zasoby; 13) testy; 14) build/pakowanie/deployment. "
        "Dla każdej technologii oznacz: WYBRANA, ALTERNATYWA lub DO WERYFIKACJI. Nie wymyślaj wersji bibliotek ani możliwości API, "
        "jeśli nie wynikają z rozmowy — oznacz je jako DO WERYFIKACJI. Dodaj proponowane drzewo plików. Dokument ma określać JAK zbudujemy system.\n"
        "===END TECHNICAL_BLUEPRINT===\n\n"
        "===BEGIN MVP_ROADMAP===\n"
        "# MVP ROADMAP / MVP Roadmap\n"
        "Podziel wdrożenie na 4–8 małych, uporządkowanych etapów z nagłówkami '## Etap 1 — ...' itd. Dla KAŻDEGO etapu podaj: cel, "
        "co najmniej 2 konkretne zadania ponumerowane, zależności (co musi być ukończone wcześniej), pliki/moduły których dotyczy, "
        "rezultat/deliverable, testy/manualne kroki weryfikacji i mierzalne kryteria ukończenia. Nie łącz wszystkich zadań w jeden ogólny akapit. "
        "Wyraźnie oznacz MUST HAVE dla MVP, SHOULD HAVE i LATER. Dodaj pierwsze 3–5 zadań, od których agent ma zacząć, "
        "ryzyka blokujące oraz Definition of Done dla całego MVP. Nie uruchamiaj kodowania — plan ma być gotowy do przekazania "
        "głównemu agentowi. Dokument ma określać W JAKIEJ KOLEJNOŚCI i PO CZYM poznamy, że praca jest skończona.\n"
        "===END MVP_ROADMAP===\n\n"
        "Oddziel fakty ustalone w warsztacie od hipotez. Nie dopisuj faktów, których nie ustalono. Odpowiedz po polsku."
    )


def build_helper_discussion_prompt(
    idea: str, agent_label: str, project_context: str, previous_turns: list[tuple[str, str]]
) -> str:
    discussion = "\n\n".join(f"[{name}]\n{text}" for name, text in previous_turns)
    return (
        f"Jesteś {agent_label} w rozmowie dwóch lokalnych modeli.\n\n"
        f"PYTANIE UŻYTKOWNIKA:\n{idea.strip()}\n\n"
        f"KONTEKST PROJEKTU:\n{project_context.strip()}\n\n"
        f"DOTYCHCZASOWA ROZMOWA:\n{discussion or 'Jesteś pierwszym rozmówcą.'}\n\n"
        "Odnieś się do wcześniejszej wypowiedzi drugiego modelu, dodaj własny punkt widzenia i zakończ "
        "konkretnymi wnioskami. To jest rozmowa i analiza — nie twórz ani nie edytuj plików. Pisz po polsku."
    )


def build_discussion_prompt(
    idea: str,
    role: BrainstormRole,
    project_context: str,
    previous_turns: list[tuple[str, str]],
    round_number: int = 1,
) -> str:
    """Backward-compatible general prompt retained for helper discussions/tests."""
    sections = [
        "POMYSŁ / ZADANIE UŻYTKOWNIKA:\n" + idea.strip(),
        "KONTEKST AKTUALNEGO PROJEKTU:\n" + (project_context.strip() or "Brak dodatkowego kontekstu projektu."),
    ]
    if previous_turns:
        sections.append("DOTYCHCZASOWA DYSKUSJA:\n" + "\n\n".join(f"[{name}]\n{text}" for name, text in previous_turns))
    sections.append("TWOJA ROLA: " + role.title + "\n" + role.focus + "\n\nNie wykonuj zmian w plikach. Odpowiedz po polsku.")
    return "\n\n---\n\n".join(sections)


def build_moderator_prompt(idea: str, turns: list[tuple[str, str]]) -> str:
    """Backward-compatible summary prompt for the read-only helper conversation."""
    discussion = "\n\n".join(f"[{name}]\n{text}" for name, text in turns)
    return (
        "Podsumuj rzeczowo rozmowę dwóch pomocniczych agentów.\n\n"
        f"PYTANIE UŻYTKOWNIKA:\n{idea}\n\nROZMOWA:\n{discussion}\n\n"
        "Wskaż zgodne wnioski, różnice zdań i konkretne rekomendacje. Pisz po polsku."
    )



_WORKSHOP_DOCUMENT_MARKERS = {
    "product_brief": ("PRODUCT_BRIEF", "PRODUCT_BRIEF.md"),
    "technical_blueprint": ("TECHNICAL_BLUEPRINT", "TECHNICAL_BLUEPRINT.md"),
    "mvp_roadmap": ("MVP_ROADMAP", "MVP_ROADMAP.md"),
}


def validate_workshop_document(key: str, content: str) -> list[str]:
    """Check whether a workshop artifact has enough substance to be handed to the coder."""
    text = (content or "").strip()
    low = text.casefold()
    issues: list[str] = []
    minimums = {"product_brief": 700, "technical_blueprint": 2400, "mvp_roadmap": 1600}
    minimum = minimums.get(key, 500)
    if len(text) < minimum:
        issues.append(f"za mało treści ({len(text)} znaków; minimum {minimum})")
    if "wersja robocza" in low and len(text) < minimum * 2:
        issues.append("dokument jest oznaczony jako wersja robocza")

    groups: dict[str, tuple[str, ...]] = {
        "product_brief": (
            "problem", "użytkownik", "wartość", "mvp", "user journey", "kryteria", "ograniczenia",
        ),
        "technical_blueprint": (
            "architektura", "moduł", "drzewo plików", "model danych", "api", "interfejs", "diagram", "test",
            "bezpieczeństwo", "błąd",
        ),
        "mvp_roadmap": (
            "etap 1", "etap 2", "zadani", "zależ", "rezultat", "test", "definition of done", "must have",
        ),
    }
    missing = [term for term in groups.get(key, ()) if term not in low]
    # A document is incomplete if too many of its intended sections are absent.
    allowed_missing = 2 if key == "product_brief" else 2
    if len(missing) > allowed_missing:
        issues.append("brak wymaganych sekcji: " + ", ".join(missing))
    if key == "technical_blueprint":
        if "```mermaid" not in low and "flowchart" not in low and "graph td" not in low and "schemat przepływu" not in low:
            issues.append("brak diagramu architektury/przepływu (Mermaid lub równoważny schemat)")
        if "sequencediagram" not in low and "diagram sekwencji" not in low and "diagram interakcji" not in low:
            issues.append("brak diagramu sekwencji głównego scenariusza użytkownika")
        if "drzewo plików" not in low and "```text" not in low and "struktura katalogów" not in low:
            issues.append("brak konkretnego drzewa plików/katalogów")
        concrete_paths = re.findall(
            r"(?im)^\s*.*?([A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)+\.[A-Za-z0-9]{1,8})\s*$", text
        )
        if len(concrete_paths) < 4:
            issues.append("drzewo plików ma mniej niż 4 konkretne ścieżki z nazwami plików")
        if not any(term in low for term in ("wireframe", "makieta tekstowa", "układ ekranów", "szkic ekranu")):
            issues.append("brak tekstowego wireframe'u ekranów i nawigacji")
        if "nawigacja" not in low and "przepływ między ekranami" not in low:
            issues.append("brak opisanej nawigacji/przepływu między ekranami")
        if not any(term in low for term in ("przycisk", "menu", "pole", "panel", "wykres", "lista")):
            issues.append("wireframe nie wymienia konkretnych elementów interfejsu")
        ui_states = sum(
            any(term in low for term in group)
            for group in (("stan pusty", "pusty"), ("ładowan", "loading"), ("sukces", "success"), ("błąd", "error"))
        )
        if ui_states < 3:
            issues.append("brak opisu co najmniej 3 stanów interfejsu: pusty/ładowanie/sukces/błąd")
        if not any(term in low for term in ("pola", "typy", "integer", "varchar", "text", "real", "relacje")):
            issues.append("model danych nie zawiera konkretnych pól i typów")
        has_api_contract = bool(re.search(r"(?im)\b(get|post|put|patch|delete)\s+/[\w./{}-]+", text)) or (
            any(term in low for term in ("kontrakt funkcji", "sygnatura funkcji", "endpoint", "metoda"))
            and any(term in low for term in ("wejście", "parametry", "request"))
            and any(term in low for term in ("wyjście", "response", "zwraca"))
        )
        if not has_api_contract:
            issues.append("brak konkretnych kontraktów API/funkcji z wejściem i wyjściem")
        if not any(term in low for term in ("odpowiedzialność", "odpowiada za", "responsibility")):
            issues.append("brak odpowiedzialności przypisanej modułom/komponentom")
    if key == "mvp_roadmap":
        if not any(term in low for term in ("must have", "must-have", "must")):
            issues.append("brak priorytetów MUST HAVE")
        if not any(term in low for term in ("definition of done", "kryteria ukończenia")):
            issues.append("brak Definition of Done")
        stage_pattern = r"(?im)^\s*(?:#{1,4}\s*)?(?:[-*]\s*)?(?:\*\*)?(?:etap|stage)\s*([1-8])\b[^\n]*"
        stage_matches = list(re.finditer(stage_pattern, text))
        stage_numbers = {match.group(1) for match in stage_matches}
        stage_count = len(stage_numbers)
        if stage_count < 4:
            issues.append(f"roadmapa zawiera tylko {stage_count} rozpoznanych etapów; wymagane są 4–8 opisane etapy")
        task_count = len(re.findall(r"(?m)^\s*(?:[-*]|\d+[.)])\s+\S", text))
        if task_count < 8:
            issues.append(f"roadmapa ma tylko {task_count} zadań w punktach; wymagane jest co najmniej 8 konkretnych zadań")
        incomplete_stages: list[str] = []
        stages_without_tasks: list[str] = []
        for index, match in enumerate(stage_matches):
            end = stage_matches[index + 1].start() if index + 1 < len(stage_matches) else len(text)
            section_text = text[match.end():end]
            section = section_text.casefold()
            checks = (
                any(term in section for term in ("cel", "goal")),
                any(term in section for term in ("zadani", "task")),
                any(term in section for term in ("zależ", "dependency", "wymaga")),
                any(term in section for term in ("pliki", "moduł", "katalog")),
                any(term in section for term in ("rezultat", "wynik", "deliverable")),
                any(term in section for term in ("test", "weryfik")),
                any(term in section for term in ("kryteria", "definition of done", "ukończenia")),
            )
            if sum(checks) < 6:
                incomplete_stages.append(match.group(1))
            concrete_tasks = re.findall(r"(?m)^\s*(?:[-*]|\d+[.)])\s+\S", section_text)
            if len(concrete_tasks) < 2:
                stages_without_tasks.append(match.group(1))
        if stages_without_tasks:
            issues.append("etapy bez co najmniej 2 konkretnych zadań: " + ", ".join(stages_without_tasks))
        if incomplete_stages:
            issues.append("etapy bez pełnego opisu celu/zadań/zależności/plików/rezultatu/testów/kryteriów: " + ", ".join(incomplete_stages))
        if not any(term in low for term in ("zależność", "zależności", "dependency", "wymaga ukończenia")):
            issues.append("brak jawnych zależności między etapami")
        if not any(term in low for term in ("pliki:", "moduły:", "dotyczy plików", "katalogi:")):
            issues.append("brak przypisania etapów do plików lub modułów")
        if not any(term in low for term in ("testy", "test:", "weryfikacja")):
            issues.append("brak planu testów/weryfikacji dla etapów")
    return issues


def build_workshop_document_repair_prompt(
    key: str, idea: str, existing_document: str, discussion: list[tuple[str, str]], issues: list[str]
) -> str:
    """Ask a specialist model to repair one concrete workshop artifact."""
    marker, filename = _WORKSHOP_DOCUMENT_MARKERS[key]
    discussion_text = "\n\n".join(f"[{role}]\n{text[:4500]}" for role, text in discussion[-4:])
    if key == "technical_blueprint":
        specification = (
            "Przygotuj pełny blueprint techniczny, minimum 2400 znaków i bez ogólników. Użyj dokładnie tych sekcji: "
            "## 1. Cel i granice systemu; ## 2. Stos technologiczny (WYBRANA/ALTERNATYWA/DO WERYFIKACJI); "
            "## 3. Architektura i przepływ danych; ## 4. Diagramy Mermaid (graph TD + sequenceDiagram); ## 5. Drzewo plików z rolą każdego pliku; "
            "## 6. Moduły, klasy i odpowiedzialności; ## 7. Model danych (tabele/obiekty, pola, typy, relacje); "
            "## 8. API i integracje (metoda, wejście, wyjście, błędy); ## 9. UI (widoki, nawigacja, wireframe, stany); "
            "## 10. Obsługa błędów i logowanie; ## 11. Bezpieczeństwo i uprawnienia; ## 12. Wydajność i zasoby; "
            "## 13. Testy; ## 14. Build, pakowanie i wdrożenie. Każdy moduł ma mieć opis odpowiedzialności, "
            "Każdy ekran ma mieć wireframe tekstowy i stany pusty/ładowanie/sukces/błąd. Model danych ma wymieniać pola, typy i relacje. "
            "API musi zawierać co najmniej 3 przykładowe kontrakty z metodą/ścieżką lub sygnaturą, wejściem, wyjściem i błędami. "
            "Drzewo plików ma zawierać minimum 4 rzeczywiste ścieżki. Każdy moduł ma mieć opis odpowiedzialności. "
            "Nie wymyślaj wersji bibliotek ani endpointów: niezweryfikowane elementy oznacz DO WERYFIKACJI."
        )
    elif key == "mvp_roadmap":
        specification = (
            "Przygotuj roadmapę minimum 1600 znaków z 4–8 ponumerowanymi etapami. Każdy etap ma mieć osobny nagłówek "
            "## Etap N — nazwa oraz pola: Cel; Zadania (co najmniej 2 konkretne, ponumerowane); Zależności; "
            "Pliki/moduły; Rezultat; Testy/weryfikacja; Kryteria ukończenia. Po etapach dodaj MUST HAVE / SHOULD HAVE / LATER, "
            "pierwsze 5 zadań do wykonania, blokery, ryzyka i Definition of Done całego MVP. Każdy etap musi zawierać minimum 2 konkretne zadania "
            "z czasownikiem i mierzalnym wynikiem oraz pola: Cel, Zadania, Zależności, Pliki/moduły, Rezultat, Testy, Kryteria ukończenia. "
            "Nie powtarzaj tych samych zadań w każdym etapie. Nie używaj ogólników typu "
            "'zbudować backend' bez rozpisania plików, interfejsów i testów."
        )
    else:
        specification = (
            "Przygotuj Product Brief: problem, użytkownicy/persony, cele i wartość, ograniczenia/założenia, "
            "2–3 kierunki, rekomendowany kierunek, zakres IN/OUT, user journey, funkcje, UI i kryteria akceptacji."
        )
    return (
        f"Uzupełnij i napraw dokument {filename}. Braki wykryte automatycznie: {', '.join(issues)}.\n\n"
        f"POMYSŁ UŻYTKOWNIKA:\n{idea[:5000]}\n\nDOTYCHCZASOWA DYSKUSJA:\n{discussion_text}\n\n"
        f"ISTNIEJĄCY DOKUMENT (możesz go poprawić i rozbudować):\n{existing_document[:6000]}\n\n"
        f"WYMAGANIA:\n{specification}\n\n"
        "Zwróć wyłącznie kompletny dokument w dokładnym formacie, bez wstępu i bez ``` wokół całości:\n"
        f"===BEGIN {marker}===\n# {filename}\n[pełna treść dokumentu]\n===END {marker}===\n"
        "Nie zapisuj plików. Odpowiedz po polsku i nie udawaj, że niezweryfikowane założenia są faktami."
    )


def extract_workshop_documents(summary: str) -> dict[str, str]:
    """Extract the three separate Markdown deliverables from Product Owner output."""
    documents: dict[str, str] = {}
    for key, (marker, _filename) in _WORKSHOP_DOCUMENT_MARKERS.items():
        pattern = rf"===BEGIN\s+{re.escape(marker)}===\s*(.*?)\s*===END\s+{re.escape(marker)}==="
        match = re.search(pattern, summary or "", flags=re.IGNORECASE | re.DOTALL)
        if match and len(match.group(1).strip()) >= 80:
            documents[key] = match.group(1).strip()
    return documents


def _fallback_workshop_document(
    key: str, idea: str, summary: str, feasibility_notes: str
) -> str:
    """Create an explicit draft rather than silently duplicating the wrong artifact."""
    if key == "product_brief":
        return (
            "# Product Brief — wersja robocza\n\n"
            "> Model nie zachował wymaganych znaczników dokumentu. Poniżej zapisano pełną końcową syntezę; "
            "przed implementacją sprawdź, czy zawiera wszystkie wymagane decyzje.\n\n"
            f"**Pomysł wyjściowy:** {idea.strip()}\n\n{summary.strip()}"
        )
    if key == "technical_blueprint":
        return (
            "# Technical Blueprint — wersja robocza\n\n"
            "> Dokument wymaga dopracowania, ponieważ model nie zwrócił osobnego bloku TECHNICAL_BLUEPRINT. "
            "Nie traktuj niepotwierdzonych technologii jako decyzji.\n\n"
            "## Materiał techniczny od Feasibility / Prototypera\n\n"
            f"{feasibility_notes.strip() or 'Brak kompletnej analizy technicznej.'}\n\n"
            "## Końcowa synteza Product Ownera\n\n"
            f"{summary.strip()}"
        )
    return (
        "# MVP Roadmap — wersja robocza\n\n"
        "> Dokument wymaga dopracowania, ponieważ model nie zwrócił osobnego bloku MVP_ROADMAP. "
        "Poniższy materiał jest punktem wyjścia, a nie potwierdzonym harmonogramem.\n\n"
        "## Wstępna kolejność prac do zatwierdzenia\n\n"
        "1. Potwierdź zakres MVP, ograniczenia i kryteria akceptacji z Product Brief.\n"
        "2. Przygotuj fundamenty projektu, zależności, konfigurację i strukturę modułów zgodnie z Technical Blueprint.\n"
        "3. Zaimplementuj najważniejszy przepływ użytkownika od początku do końca.\n"
        "4. Dodaj obsługę błędów, logowanie i testy krytycznych ścieżek.\n"
        "5. Zweryfikuj kryteria akceptacji, przygotuj uruchamianie i dokumentację.\n\n"
        "## Materiał źródłowy Product Ownera\n\n"
        f"{summary.strip()}"
    )


def save_workshop_documents(
    project, idea: str, summary: str, feasibility_notes: str = "",
    document_overrides: dict[str, str] | None = None,
) -> dict[str, str]:
    """Persist Product Brief, Technical Blueprint and MVP Roadmap in project memory."""
    memory_dir = getattr(project, "memory_dir", None)
    if memory_dir is None:
        raise RuntimeError("Nie można zapisać dokumentów warsztatu bez otwartego projektu.")
    memory_dir = Path(memory_dir)
    memory_dir.mkdir(parents=True, exist_ok=True)
    extracted = extract_workshop_documents(summary)
    overrides = document_overrides or {}
    paths: dict[str, str] = {}
    for key, (_marker, filename) in _WORKSHOP_DOCUMENT_MARKERS.items():
        body = overrides.get(key) or extracted.get(key) or _fallback_workshop_document(key, idea, summary, feasibility_notes)
        quality_issues = validate_workshop_document(key, body)
        if quality_issues:
            body = (
                f"# {filename} — WERSJA ROBOCZA / WYMAGA UZUPEŁNIENIA\n\n"
                "> Automatyczna kontrola wykryła braki; dokumentu nie należy traktować jako kompletnego planu.\n\n"
                "## Braki do uzupełnienia\n"
                + "\n".join(f"- {issue}" for issue in quality_issues)
                + "\n\n## Dostępna treść\n\n"
                + body
            )
        content = (
            f"{body.rstrip()}\n\n---\n"
            f"_Wygenerowano w Local Code Studio · {time.strftime('%Y-%m-%d %H:%M:%S')}_\n"
        )
        target = memory_dir / filename
        target.write_text(content, encoding="utf-8")
        paths[key] = f".agent/{filename}"
    if hasattr(project, "update_state"):
        project.update_state(
            product_brief=paths["product_brief"],
            technical_blueprint=paths["technical_blueprint"],
            mvp_roadmap=paths["mvp_roadmap"],
            last_task="Warsztat produktu: " + idea[:220],
        )
    if hasattr(project, "append_changelog"):
        project.append_changelog(
            "Utworzono trzy dokumenty warsztatu: `.agent/PRODUCT_BRIEF.md`, "
            "`.agent/TECHNICAL_BLUEPRINT.md` i `.agent/MVP_ROADMAP.md`. Implementacja nie została uruchomiona."
        )
    return paths


def save_product_brief(project, idea: str, summary: str) -> str:
    """Backward-compatible wrapper for older callers/tests."""
    return save_workshop_documents(project, idea, summary).get("product_brief", ".agent/PRODUCT_BRIEF.md")


def brainstorm_timeouts(model: str, *, moderator: bool = False, default_timeout: int = 300) -> tuple[int, int]:
    """Return total and idle timeouts; no output-token cap is imposed.

    All previous 0.9.4 total response windows are extended by one minute.
    Idle timeouts stay unchanged: they detect a stalled stream, not a long but
    actively progressing Thinking response.
    """
    family = (model or "").casefold().split(":", 1)[0]
    if family == "qwen3.5":
        total, idle = (210, 45) if moderator else (225, 45)
    elif "coder" in family or family in {"codellama", "starcoder", "starcoder2"}:
        total, idle = (115, 22) if moderator else (135, 28)
    else:
        total, idle = (130, 28) if moderator else (155, 35)
    return min(max(10, int(default_timeout)), total), idle

