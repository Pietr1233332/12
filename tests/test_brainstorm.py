import unittest
from pathlib import Path

from app.core.brainstorm import (
    BRAINSTORM_ROLES,
    build_creative_researcher_prompt,
    build_feasibility_prototyper_prompt,
    build_helper_discussion_prompt,
    build_moderator_prompt,
    build_product_owner_decision_prompt,
    build_product_owner_kickoff_prompt,
    brainstorm_timeouts,
    resolve_brainstorm_models,
    save_product_brief,
    save_workshop_documents,
    extract_workshop_documents,
    select_brainstorm_roles,
)


class ProductWorkshopRoleTests(unittest.TestCase):
    def test_workshop_has_exactly_the_three_requested_roles(self):
        roles = select_brainstorm_roles(3)
        self.assertEqual(len(roles), 3)
        self.assertEqual([role.key for role in roles], ["product_owner", "explorer", "feasibility"])
        self.assertIn("Moderator / Product Owner", roles[0].title)
        self.assertIn("Eksplorator / Kreatywny Researcher", roles[1].title)
        self.assertIn("Feasibility & Prototyper", roles[2].title)
        self.assertEqual(len(BRAINSTORM_ROLES), 3)

    def test_agent_one_frames_problem_without_evaluating_ideas(self):
        prompt = build_product_owner_kickoff_prompt(
            "Aplikacja do monitorowania zasobów",
            "Windows, RTX 2080 Ti, projekt pusty",
        )
        self.assertIn("ETAP 1/4", prompt)
        self.assertIn("Problem do rozwiązania", prompt)
        self.assertIn("użytkownik", prompt)
        self.assertIn("ograniczenia", prompt)
        self.assertIn("NIE oceniaj", prompt)
        self.assertIn("Windows, RTX 2080 Ti", prompt)

    def test_agent_two_generates_ideas_without_early_criticism(self):
        prompt = build_creative_researcher_prompt(
            "Monitor zasobów",
            "Projekt Windows",
            "Problem: brak jednego panelu CPU/GPU/RAM",
        )
        self.assertIn("ETAP 2/4", prompt)
        self.assertIn("5–8 różnych koncepcji", prompt)
        self.assertIn("persony", prompt)
        self.assertIn("user journey", prompt)
        self.assertIn("Nie oceniaj pomysłów jako złe", prompt)

    def test_agent_three_checks_feasibility_and_sketches_mvp_api_ui(self):
        prompt = build_feasibility_prototyper_prompt(
            "Monitor zasobów", "Projekt Windows", "Problem framing", "Pomysły Researchera"
        )
        self.assertIn("ETAP 3/4", prompt)
        self.assertIn("ryzyka", prompt)
        self.assertIn("MVP", prompt)
        self.assertIn("API", prompt)
        self.assertIn("UI", prompt)
        self.assertIn("koszt/złożoność", prompt)
        self.assertIn("diagram architektury Mermaid", prompt)
        self.assertIn("sequenceDiagram", prompt)
        self.assertIn("drzewo plików", prompt)
        self.assertIn("tekstowy wireframe", prompt)

    def test_agent_one_selects_two_or_three_directions_and_creates_brief(self):
        prompt = build_product_owner_decision_prompt(
            "Monitor zasobów",
            [("Agent 2", "Pomysł A i B"), ("Agent 3", "Ryzyka i MVP")],
        )
        self.assertIn("ETAP 4/4", prompt)
        self.assertIn("2–3 sensowne kierunki", prompt)
        self.assertIn("PRODUCT BRIEF", prompt)
        self.assertIn("TECHNICAL_BLUEPRINT", prompt)
        self.assertIn("MVP_ROADMAP", prompt)
        self.assertIn("===BEGIN PRODUCT_BRIEF===", prompt)
        self.assertIn("===BEGIN TECHNICAL_BLUEPRINT===", prompt)
        self.assertIn("===BEGIN MVP_ROADMAP===", prompt)
        self.assertIn("Zakres MVP (IN)", prompt)
        self.assertIn("Poza zakresem (OUT)", prompt)
        self.assertIn("Definition of Done", prompt)
        self.assertIn("Agent 3", prompt)


class BrainstormModelSelectionTests(unittest.TestCase):
    def test_explicit_models_are_assigned_to_three_product_roles(self):
        participants, product_owner = resolve_brainstorm_models(
            3,
            ["qwen3.5:9b", "qwen2.5-coder:7b", "deepseek-r1:8b"],
            "qwen3.5:9b",
            "qwen3.5:4b",
            ["qwen2.5-coder:7b", "deepseek-r1:8b", "qwen3.5:9b"],
            "deepseek-r1:8b",
        )
        self.assertEqual(participants, ["qwen2.5-coder:7b", "deepseek-r1:8b", "qwen3.5:9b"])
        # Agent 1 doubles as the moderator and uses the same selected model.
        self.assertEqual(product_owner, "qwen2.5-coder:7b")

    def test_missing_helper_model_falls_back_to_main_model(self):
        participants, product_owner = resolve_brainstorm_models(
            3, ["qwen3.5:9b"], "qwen3.5:9b", "qwen3.5:4b", None, None
        )
        self.assertEqual(participants, ["qwen3.5:9b"] * 3)
        self.assertEqual(product_owner, "qwen3.5:9b")

    def test_helper_chat_resolves_two_models(self):
        participants, moderator = resolve_brainstorm_models(
            2,
            ["qwen3.5:9b", "qwen3.5:4b"],
            "qwen3.5:9b", "qwen3.5:4b", None, None,
        )
        self.assertEqual(participants, ["qwen3.5:9b", "qwen3.5:4b"])
        self.assertEqual(moderator, "qwen3.5:9b")

    def test_explicit_uninstalled_model_is_reported(self):
        with self.assertRaisesRegex(ValueError, "qwen2.5-coder:7b"):
            resolve_brainstorm_models(
                3, ["qwen3.5:9b"], "qwen3.5:9b", "qwen3.5:4b",
                ["qwen3.5:9b", "qwen2.5-coder:7b", "qwen3.5:9b"], "qwen3.5:9b"
            )


class BrainstormTimeoutPolicyTests(unittest.TestCase):
    def test_all_model_families_get_one_extra_minute_total_time(self):
        expected = {
            "qwen3.5:9b": ((225, 45), (210, 45)),
            "qwen2.5-coder:7b": ((135, 28), (115, 22)),
            "llama3.1:8b": ((155, 35), (130, 28)),
        }
        for model, (participant, moderator) in expected.items():
            with self.subTest(model=model):
                self.assertEqual(brainstorm_timeouts(model, default_timeout=300), participant)
                self.assertEqual(brainstorm_timeouts(model, moderator=True, default_timeout=300), moderator)

    def test_idle_timeout_is_not_extended(self):
        self.assertEqual(brainstorm_timeouts("qwen3.5:9b", default_timeout=300)[1], 45)
        self.assertEqual(brainstorm_timeouts("qwen2.5-coder:7b", default_timeout=300)[1], 28)
        self.assertEqual(brainstorm_timeouts("llama3.1:8b", default_timeout=300)[1], 35)

    def test_default_timeout_still_caps_the_per_model_total(self):
        self.assertEqual(brainstorm_timeouts("qwen3.5:9b", default_timeout=180), (180, 45))

    def test_worker_does_not_pass_num_predict(self):
        import ast
        source = Path("app/agent/brainstorm_worker.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        chat_calls = [
            node for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "chat"
        ]
        self.assertTrue(chat_calls)
        for call in chat_calls:
            self.assertNotIn("num_predict", {kw.arg for kw in call.keywords})
        self.assertNotIn("max_output_tokens", source)

    def test_worker_accepts_extended_timeout_ceiling(self):
        source = Path("app/agent/brainstorm_worker.py").read_text(encoding="utf-8")
        self.assertIn("self.request_timeout = max(30, min(int(request_timeout), 360))", source)
        self.assertIn("default_timeout = min(self.request_timeout, 360)", source)


class WorkshopArtifactTests(unittest.TestCase):
    def _structured_summary(self):
        return (
            "===BEGIN PRODUCT_BRIEF===\n# Product Brief\nProblem and MVP scope for the user. "
            "Includes the target user, features, IN/OUT scope, user journey and acceptance criteria.\n"
            "===END PRODUCT_BRIEF===\n"
            "===BEGIN TECHNICAL_BLUEPRINT===\n# Technical Blueprint\nArchitecture, modules, dependencies, "
            "API contracts, data model, logging, security and test strategy for the implementation.\n"
            "===END TECHNICAL_BLUEPRINT===\n"
            "===BEGIN MVP_ROADMAP===\n# MVP Roadmap\nStage one foundations, stage two core features, "
            "stage three tests and packaging, with dependencies and Definition of Done.\n"
            "===END MVP_ROADMAP==="
        )

    def test_extracts_three_separate_workshop_documents(self):
        docs = extract_workshop_documents(self._structured_summary())
        self.assertEqual(set(docs), {"product_brief", "technical_blueprint", "mvp_roadmap"})
        self.assertIn("Product Brief", docs["product_brief"])
        self.assertIn("Architecture", docs["technical_blueprint"])
        self.assertIn("Stage one", docs["mvp_roadmap"])

    def test_saves_three_documents_and_updates_project_state(self):
        import tempfile
        from app.core.project import ProjectManager
        with tempfile.TemporaryDirectory() as tmp:
            project = ProjectManager()
            project.open(tmp)
            paths = save_workshop_documents(project, "Monitor zasobów", self._structured_summary())
            self.assertEqual(paths, {
                "product_brief": ".agent/PRODUCT_BRIEF.md",
                "technical_blueprint": ".agent/TECHNICAL_BLUEPRINT.md",
                "mvp_roadmap": ".agent/MVP_ROADMAP.md",
            })
            for filename in ("PRODUCT_BRIEF.md", "TECHNICAL_BLUEPRINT.md", "MVP_ROADMAP.md"):
                self.assertTrue((project.memory_dir / filename).is_file())
            state = (project.memory_dir / "CURRENT_STATE.json").read_text(encoding="utf-8")
            self.assertIn("technical_blueprint", state)
            self.assertIn("mvp_roadmap", state)

    def test_fallback_still_creates_three_explicit_draft_artifacts(self):
        import tempfile
        from app.core.project import ProjectManager
        with tempfile.TemporaryDirectory() as tmp:
            project = ProjectManager()
            project.open(tmp)
            paths = save_workshop_documents(
                project, "Monitor zasobów", "Niepoprawna odpowiedź bez znaczników", "Analiza API i ryzyk technicznych."
            )
            self.assertEqual(len(paths), 3)
            blueprint = (project.memory_dir / "TECHNICAL_BLUEPRINT.md").read_text(encoding="utf-8")
            roadmap = (project.memory_dir / "MVP_ROADMAP.md").read_text(encoding="utf-8")
            self.assertIn("Analiza API", blueprint)
            self.assertIn("Wstępna kolejność prac", roadmap)

    def test_quality_validator_rejects_placeholder_blueprint_and_roadmap(self):
        from app.core.brainstorm import validate_workshop_document
        self.assertTrue(validate_workshop_document("technical_blueprint", "wersja robocza"))
        self.assertTrue(validate_workshop_document("mvp_roadmap", "brak szczegółów"))

    def test_quality_validator_accepts_structured_technical_plan(self):
        from app.core.brainstorm import validate_workshop_document
        blueprint = """
        # Technical Blueprint
        ## Architektura i przepływ danych
        ```mermaid
        graph TD; UI-->MonitorService; MonitorService-->Adapters; Adapters-->Repository; Repository-->Dashboard
        ```
        ```mermaid
        sequenceDiagram
          User->>UI: Otwiera widok
          UI->>MonitorService: request_metrics()
          MonitorService->>Adapters: collect()
          Adapters-->>Repository: MetricSample
          Repository-->>UI: snapshot
        ```
        Aplikacja jest podzielona na warstwy prezentacji, usług, adapterów systemowych i trwałego magazynu.
        Dane telemetryczne przepływają od adaptera systemowego do walidatora, następnie do repozytorium i widoków.
        ## Stos technologiczny
        WYBRANA: Python oraz PySide6 dla desktopowego interfejsu. ALTERNATYWA: .NET i Avalonia.
        Biblioteki do odczytu CPU i RAM zostaną zweryfikowane podczas prototypu. Dostęp do GPU wymaga adaptera
        właściwego dla producenta; nie należy zakładać, że każdy sterownik udostępnia temperaturę.
        ## Moduły i drzewo plików
        ```text
        app/main.py
        app/ui/main_window.py
        app/core/monitor_service.py
        app/adapters/cpu_adapter.py
        app/adapters/gpu_adapter.py
        app/data/repository.py
        tests/test_monitor_service.py
        ```
        Moduł ui odpowiada za prezentację, core za harmonogram pomiarów, adapters za odczyty sprzętowe,
        a repository za historię i konfigurację. Każdy moduł ma jedną odpowiedzialność i komunikuje się przez jawny interfejs.
        UI odpowiada za prezentację, MonitorService odpowiada za orkiestrację, adaptery odpowiadają za źródła systemowe,
        a repository odpowiada za trwałość danych.
        ## Klasy i usługi
        MonitorService koordynuje adaptery. CpuAdapter i GpuAdapter pobierają surowe pomiary.
        DiskService odczytuje pojemność woluminów. HistoryRepository zapisuje próbki i udostępnia zapytania.
        ## Model danych
        Tabela Metric ma id INTEGER, name TEXT, value REAL, unit TEXT, source TEXT i timestamp DATETIME.
        Relacja: jedna kategoria metryki posiada wiele próbek. Ustawienia są przechowywane oddzielnie.
        ## API i kontrakty
        GET /metrics zwraca listę pomiarów {name, value, unit, timestamp}; błędy adapterów są zwracane jako
        status unavailable wraz z kodem i opisem. GET /disks zwraca mount, total_bytes, used_bytes i free_bytes.
        Kontrakt funkcji collect_metrics(interval_seconds: int) przyjmuje interwał, zwraca listę MetricSample i może
        zwrócić AdapterUnavailable; kontrakt export_history(start, end, format) zwraca ścieżkę pliku albo ExportError.
        ## Interfejs i wireframe
        Ekran główny pokazuje kafle CPU, GPU, RAM i dysków; drugi widok zawiera historię i wykresy.
        Panel ustawień wybiera częstotliwość próbkowania. Wireframe ekranu głównego: pasek statusu, nawigacja boczna,
        kafle metryk, duży wykres, tabela dysków i przycisk eksportu. Wireframe historii: wybór zakresu dat, filtr kategorii,
        wykres linii i tabela próbek. Stany UI: stan pusty pokazuje instrukcję pierwszego pomiaru, ładowanie pokazuje spinner,
        sukces wyświetla ostatni pomiar i znacznik czasu, błąd pokazuje źródło problemu i przycisk ponowienia.
        ## Obsługa błędów i logowanie
        Rejestr zdarzeń i błędów zawiera źródło, czas, kategorię i komunikat. Brak uprawnień nie zatrzymuje całej aplikacji.
        ## Bezpieczeństwo i wydajność
        Odczyty lokalne, brak wysyłania telemetryki na zewnątrz. Częstotliwość próbkowania jest ograniczona,
        a historia ma rotację/pruning, aby nie rosła bez końca.
        ## Testy
        Testy jednostkowe adapterów z mockami, testy integracyjne MonitorService oraz testy ręczne na Windows.
        ## Build i wdrożenie
        Pakowanie przez PyInstaller, kontrola plików danych i próba uruchomienia na czystym Windows.
        """
        self.assertEqual(validate_workshop_document("technical_blueprint", blueprint), [])

    def test_quality_validator_rejects_missing_sequence_diagram_and_wireframe_details(self):
        from app.core.brainstorm import validate_workshop_document
        blueprint = self._valid_technical_blueprint_for_validation()
        issues = validate_workshop_document("technical_blueprint", blueprint)
        self.assertIn("brak diagramu sekwencji głównego scenariusza użytkownika", issues)

    def _valid_technical_blueprint_for_validation(self):
        return """
        # Technical Blueprint
        ## Architektura i diagram
        ```mermaid
        graph TD; UI-->Service; Service-->Repository
        ```
        ## Drzewo plików
        ```text
        app/main.py
        app/ui/window.py
        app/core/service.py
        app/data/store.py
        ```
        ## Moduły i odpowiedzialność
        UI odpowiada za ekran i przyciski, Service za logikę, Repository za zapis.
        ## Model danych
        Metric ma id INTEGER, value REAL, label TEXT i relacje do Source.
        ## API
        GET /metrics przyjmuje filtr i zwraca listę pomiarów albo błąd.
        ## UI wireframe
        Wireframe ekranu głównego: panel, menu, przycisk odświeżania, pole filtra.
        Nawigacja prowadzi do drugiego widoku historii. Stany: pusty, ładowanie, sukces i błąd.
        ## Testy, bezpieczeństwo, obsługa błędów
        Testy jednostkowe, uprawnienia minimalne i logowanie wyjątków.
        """

    def _valid_roadmap(self):
        return """
# MVP Roadmap
## Etap 1 — Fundamenty
Cel: uruchomić szkielet aplikacji i konfigurację.
Zadania:
1. Utworzyć strukturę katalogów oraz punkt startowy.
2. Dodać konfigurację i logowanie.
Zależności: brak, etap początkowy.
Pliki/moduły: app/main.py, app/config.py, app/logging.py.
Rezultat: aplikacja startuje z pustym widokiem.
Testy: test uruchomienia i test konfiguracji.
Kryteria ukończenia: oba testy przechodzą.

## Etap 2 — Adaptery danych
Cel: pobierać metryki systemowe.
Zadania:
1. Dodać adapter CPU i RAM.
2. Dodać adapter GPU i dysków z obsługą braku sterownika.
Zależności: ukończony etap 1.
Pliki/moduły: app/adapters/cpu.py, app/adapters/gpu.py.
Rezultat: adaptery zwracają ujednolicone próbki.
Testy: testy jednostkowe adapterów z mockami.
Kryteria ukończenia: adaptery zwracają wartości lub kontrolowany status niedostępności.

## Etap 3 — Interfejs i historia
Cel: prezentować pomiary i historię.
Zadania:
1. Dodać kafle i wykresy metryk.
2. Dodać tabelę dysków oraz zapis historii.
Zależności: adaptery z etapu 2.
Pliki/moduły: app/ui/dashboard.py, app/data/repository.py.
Rezultat: użytkownik widzi metryki i historię.
Testy: test widoku, repozytorium i integracji.
Kryteria ukończenia: wszystkie kluczowe kategorie są widoczne.

## Etap 4 — Stabilizacja i pakowanie
Cel: przygotować aplikację do codziennego używania.
Zadania:
1. Dodać obsługę błędów i rotację historii.
2. Zbudować paczkę EXE i wykonać test na czystym Windows.
Zależności: etapy 1–3.
Pliki/moduły: app/core/errors.py, tests/, packaging/.
Rezultat: powtarzalny build oraz instrukcja uruchomienia.
Testy: testy regresji, uruchomienie na czystym Windows i kontrola logów.
Kryteria ukończenia: build uruchamia się i wszystkie testy przechodzą.

## Priorytety
MUST HAVE: start, podstawowe metryki, historia i build. SHOULD HAVE: eksport. LATER: motywy.
Pierwsze 5 zadań: struktura, konfiguracja, logger, adapter CPU, adapter RAM.
Zależności między etapami opisano powyżej.
Definition of Done: wszystkie kryteria etapów spełnione, testy zielone, build działa i dokumentacja jest kompletna.
"""

    def test_quality_validator_accepts_roadmap_with_four_actionable_stages(self):
        from app.core.brainstorm import validate_workshop_document
        self.assertEqual(validate_workshop_document("mvp_roadmap", self._valid_roadmap()), [])

    def test_quality_validator_rejects_roadmap_without_two_tasks_per_stage(self):
        from app.core.brainstorm import validate_workshop_document
        import re
        weak = re.sub(r"(?m)^\s*2\. Dodać konfigurację i logowanie\.\s*$\n?", "", self._valid_roadmap())
        self.assertTrue(any("co najmniej 2 konkretnych zadań" in issue for issue in validate_workshop_document("mvp_roadmap", weak)))

    def test_repair_prompt_requires_single_structured_document(self):
        from app.core.brainstorm import build_workshop_document_repair_prompt
        prompt = build_workshop_document_repair_prompt(
            "technical_blueprint", "Monitor zasobów", "wersja robocza", [], ["brak diagramu"]
        )
        self.assertIn("===BEGIN TECHNICAL_BLUEPRINT===", prompt)
        self.assertIn("Diagramy Mermaid", prompt)
        self.assertIn("sequenceDiagram", prompt)
        self.assertIn("Drzewo plików", prompt)
        self.assertIn("wireframe tekstowy", prompt)

    def test_agent_memory_prioritizes_all_three_workshop_artifacts(self):
        import tempfile
        from app.core.project import ProjectManager
        with tempfile.TemporaryDirectory() as tmp:
            project = ProjectManager()
            project.open(tmp)
            for name, content in (
                ("PRODUCT_BRIEF.md", "PRODUCT_SCOPE_TEST"),
                ("TECHNICAL_BLUEPRINT.md", "TECHNICAL_ARCH_TEST"),
                ("MVP_ROADMAP.md", "ROADMAP_ORDER_TEST"),
            ):
                (project.memory_dir / name).write_text(content, encoding="utf-8")
            context = project.memory_context(max_chars=5600)
            self.assertIn("PRODUCT_SCOPE_TEST", context)
            self.assertIn("TECHNICAL_ARCH_TEST", context)
            self.assertIn("ROADMAP_ORDER_TEST", context)


class HelperDiscussionTests(unittest.TestCase):
    def test_helper_chat_still_has_two_model_conversation_prompt(self):
        prompt = build_helper_discussion_prompt(
            "Jak zorganizować projekt?", "Agent pomocniczy", "Projekt Python",
            [("Agent główny", "Warto użyć modułów.")],
        )
        self.assertIn("Agent pomocniczy", prompt)
        self.assertIn("Warto użyć modułów", prompt)
        self.assertIn("nie twórz ani nie edytuj plików", prompt)

    def test_helper_moderator_summary_still_summarizes_dialogue(self):
        prompt = build_moderator_prompt(
            "Nowy moduł", [("Agent główny", "SQLite"), ("Agent pomocniczy", "JSON")]
        )
        self.assertIn("Agent główny", prompt)
        self.assertIn("Agent pomocniczy", prompt)
        self.assertIn("różnice zdań", prompt)


class ProductWorkshopWorkerFlowTests(unittest.TestCase):
    def test_worker_uses_the_four_steps_in_the_required_order(self):
        source = Path("app/agent/brainstorm_worker.py").read_text(encoding="utf-8")
        start = source.index("def _run_product_design_workshop")
        end = source.index("def _run_helper_chat", start)
        method = source[start:end]
        markers = [
            "build_product_owner_kickoff_prompt",
            "build_creative_researcher_prompt",
            "build_feasibility_prototyper_prompt",
            "build_product_owner_decision_prompt",
            "save_workshop_documents",
        ]
        positions = [method.index(marker) for marker in markers]
        self.assertEqual(positions, sorted(positions))
        self.assertIn("models[0]", method)
        self.assertIn("models[1]", method)
        self.assertIn("models[2]", method)

    def test_product_workshop_does_not_run_tools_or_write_source_files(self):
        source = Path("app/agent/brainstorm_worker.py").read_text(encoding="utf-8")
        start = source.index("def _run_product_design_workshop")
        end = source.index("def _run_helper_chat", start)
        method = source[start:end]
        self.assertNotIn("write_project_file", method)
        self.assertNotIn("run_project_command", method)
        self.assertIn("Implementacja nie została uruchomiona", Path("app/core/brainstorm.py").read_text(encoding="utf-8"))


class ProductBriefContextTests(unittest.TestCase):
    def test_product_brief_is_prioritized_in_project_memory_context(self):
        import tempfile
        from app.core.project import ProjectManager
        with tempfile.TemporaryDirectory() as tmp:
            project = ProjectManager()
            project.open(tmp)
            brief = project.memory_dir / "PRODUCT_BRIEF.md"
            brief.write_text("# Product Brief\\n\\nMVP ma monitorować CPU i GPU.", encoding="utf-8")
            context = project.memory_context(max_chars=3500)
            self.assertIn("PRODUCT_BRIEF.md", context)
            self.assertIn("MVP ma monitorować CPU i GPU", context)

    def test_workshop_can_persist_a_product_brief_to_project_memory(self):
        import tempfile
        from app.core.project import ProjectManager
        with tempfile.TemporaryDirectory() as tmp:
            project = ProjectManager()
            project.open(tmp)
            relative = save_product_brief(project, "Monitor zasobów", "## Zakres MVP\nCPU, GPU i RAM.")
            self.assertEqual(relative, ".agent/PRODUCT_BRIEF.md")
            content = (project.memory_dir / "PRODUCT_BRIEF.md").read_text(encoding="utf-8")
            self.assertIn("Monitor zasobów", content)
            self.assertIn("CPU, GPU i RAM", content)


if __name__ == "__main__":
    unittest.main()
