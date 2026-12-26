import json
import tempfile
import unittest
from pathlib import Path

from app.core.task_continuation import (
    build_code_continuation_prompt,
    compact_messages_for_continuation,
    describe_agent_action,
    is_context_overflow_error,
)


class ContextContinuationTests(unittest.TestCase):
    def test_detects_common_context_overflow_messages(self):
        self.assertTrue(is_context_overflow_error("input length exceeds the context length"))
        self.assertTrue(is_context_overflow_error("prompt is too long for requested num_ctx"))
        self.assertFalse(is_context_overflow_error("connection refused"))

    def test_compaction_preserves_goal_actions_and_files_without_tool_protocol(self):
        messages = [
            {"role": "system", "content": "System instructions"},
            {"role": "user", "content": "Stwórz aplikację"},
            {"role": "assistant", "content": "Zrobiłem analizę."},
            {"role": "assistant", "tool_calls": [{"function": {"name": "write_project_file"}}]},
            {"role": "tool", "tool_name": "write_project_file", "content": "Zapisano main.py"},
        ]
        compacted = compact_messages_for_continuation(
            messages,
            task_goal="Stwórz aplikację do monitorowania komputera",
            action_notes=["Zapisano main.py"],
            files_written=["main.py"],
            continuation_number=1,
            max_chars=9000,
        )
        self.assertEqual([item["role"] for item in compacted], ["system", "user"])
        self.assertIn("Stwórz aplikację do monitorowania", compacted[1]["content"])
        self.assertIn("Zapisano main.py", compacted[1]["content"])
        self.assertNotIn("tool_calls", compacted[0])

    def test_compaction_bounds_system_and_snapshot(self):
        messages = [{"role": "system", "content": "S" * 50000}, {"role": "user", "content": "U" * 50000}]
        compacted = compact_messages_for_continuation(
            messages, task_goal="Cel", action_notes=[], files_written=[], continuation_number=2, max_chars=8000
        )
        self.assertLess(len(compacted[0]["content"]), 10000)
        self.assertLess(len(compacted[1]["content"]), 8100)

    def test_code_button_can_resume_active_checkpoint_without_text(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / ".agent").mkdir()
            (root / ".agent" / "ACTIVE_TASK.json").write_text(json.dumps({
                "status": "paused", "goal": "Zbuduj monitor systemu", "next_step": "Dokończ widok wykresów"
            }), encoding="utf-8")
            prompt = build_code_continuation_prompt([], root)
        self.assertIn("KONTYNUUJ ZAPISANE ZADANIE", prompt)
        self.assertIn("Zbuduj monitor systemu", prompt)

    def test_code_button_uses_project_workshop_docs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            agent_dir = root / ".agent"
            agent_dir.mkdir()
            (agent_dir / "PRODUCT_BRIEF.md").write_text("Brief", encoding="utf-8")
            (agent_dir / "TECHNICAL_BLUEPRINT.md").write_text("Blueprint", encoding="utf-8")
            (agent_dir / "MVP_ROADMAP.md").write_text("Roadmap", encoding="utf-8")
            prompt = build_code_continuation_prompt([{"role": "user", "content": "Stwórz monitor CPU/GPU"}], root)
        self.assertIn("PRODUCT_BRIEF.md", prompt)
        self.assertIn("TECHNICAL_BLUEPRINT.md", prompt)
        self.assertIn("MVP_ROADMAP.md", prompt)
        self.assertIn("Stwórz monitor CPU/GPU", prompt)

    def test_code_button_reports_when_no_context_exists(self):
        with tempfile.TemporaryDirectory() as temp:
            self.assertEqual(build_code_continuation_prompt([], temp), "")


class AgentActionReportTests(unittest.TestCase):
    def test_file_write_reports_what_was_done_and_next_stage(self):
        what, next_step = describe_agent_action(
            "write_project_file", {"path": "src/main.py"}, "Zapisano src/main.py. Zmiana została odnotowana."
        )
        self.assertIn("src/main.py", what)
        self.assertTrue(next_step)

    def test_run_command_reports_failure_followup(self):
        what, next_step = describe_agent_action(
            "run_project_command", {}, "Kod zakończenia: 1\nWyjście:\nImportError"
        )
        self.assertIn("kod zakończenia: 1", what)
        self.assertIn("poprawię błędy", next_step)

    def test_attached_file_read_failure_is_not_reported_as_success(self):
        what, next_step = describe_agent_action(
            "read_attached_file", {"path": "C:/outside/App.axaml"}, "Odmowa odczytu: plik jest binarny lub nieobsługiwany."
        )
        self.assertIn("Nie udało się odczytać", what)
        self.assertIn("Sprawdzę format", next_step)

    def test_command_launch_failure_is_not_reported_as_success(self):
        what, next_step = describe_agent_action(
            "run_project_command", {}, "Nie udało się uruchomić procesu: plik wykonywalny nie istnieje."
        )
        self.assertIn("Nie udało się uruchomić", what)
        self.assertIn("nie będę zakładać", next_step)

    def test_project_file_listing_failure_is_not_reported_as_success(self):
        what, next_step = describe_agent_action(
            "list_project_files", {}, "Odmowa: katalog poza projektem."
        )
        self.assertIn("Nie udało się pobrać", what)
        self.assertIn("uprawnienia", next_step)

    def test_unsupported_attachment_format_is_not_reported_as_read(self):
        what, next_step = describe_agent_action(
            "read_attached_file", {"path": "C:/outside/data.bin"}, "Nieobsługiwany format załącznika: .bin"
        )
        self.assertIn("Nie udało się odczytać", what)
        self.assertIn("format", next_step)


class CodeButtonAndProgressWiringTests(unittest.TestCase):
    def test_code_button_emits_even_when_text_and_attachments_are_empty(self):
        source = Path("app/ui/chat_panel.py").read_text(encoding="utf-8")
        method = source.split("    def _code(self) -> None:", 1)[1].split("    def _send_helper", 1)[0]
        self.assertIn("self.code_requested.emit(payload, attachments)", method)
        self.assertIn("__AUTO_CONTINUE_FROM_PROJECT__", method)
        self.assertIn("dotychczasowej rozmowy", method)

    def test_main_window_resolves_empty_code_command_from_history_or_checkpoint(self):
        source = Path("app/ui/main_window.py").read_text(encoding="utf-8")
        self.assertIn("build_code_continuation_prompt(self.chat_history, self.project.root)", source)
        self.assertIn("__AUTO_CONTINUE_FROM_PROJECT__", source)

    def test_chat_font_is_slightly_larger(self):
        source = Path("app/ui/chat_panel.py").read_text(encoding="utf-8")
        self.assertIn("font-size:11.5pt", source)
        self.assertIn("font-size:10.5pt", source)

    def test_paused_checkpoint_is_not_presented_as_completed(self):
        main_source = Path("app/ui/main_window.py").read_text(encoding="utf-8")
        chat_source = Path("app/ui/chat_panel.py").read_text(encoding="utf-8")
        completed_block = main_source.split("def _agent_completed(", 1)[1].split("def _agent_failed(", 1)[0]
        self.assertIn('if not helper and checkpoint_status == "paused":', completed_block)
        self.assertIn("append_paused_message", completed_block)
        self.assertIn("activity_status = \"paused\"", completed_block)
        self.assertIn("ZADANIE WSTRZYMANE — POSTĘP ZAPISANY", chat_source)

    def test_task_checkpoint_keeps_original_goal_actions_and_next_step(self):
        source = Path("app/agent/agent_worker.py").read_text(encoding="utf-8")
        self.assertIn("self._effective_task_goal or self.user_text", source)
        self.assertIn("## Potwierdzone działania", source)
        self.assertIn("## Następny etap", source)

    def test_agent_worker_persists_checkpoint_and_reports_each_tool_action(self):
        source = Path("app/agent/agent_worker.py").read_text(encoding="utf-8")
        self.assertIn("ACTIVE_TASK.json", source)
        self.assertIn("self._record_action(name", source)
        self.assertIn("compact_messages_for_continuation", source)
        self.assertIn("is_context_overflow_error(exc)", source)


if __name__ == "__main__":
    unittest.main()
