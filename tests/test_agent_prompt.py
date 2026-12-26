import tempfile
import unittest
from pathlib import Path

from app.core.agent_prompt import build_agent_system_prompt, should_nudge_to_implement, should_allow_run


class AgentPromptTests(unittest.TestCase):
    def test_empty_project_prompt_requires_mvp_and_batch_write(self):
        prompt = build_agent_system_prompt(Path("C:/empty"), [], "memory", build_mode=True)
        self.assertIn("PROJEKT JEST PUSTY", prompt)
        self.assertIn("write_project_files", prompt)
        self.assertIn("TRYB IMPLEMENTACJI", prompt)
        self.assertIn("Nie pokazuj okien diff", prompt)

    def test_existing_project_file_list_is_in_prompt(self):
        prompt = build_agent_system_prompt(Path("C:/app"), ["src/main.py", "README.md"], "memory")
        self.assertIn("src/main.py", prompt)
        self.assertIn("README.md", prompt)

    def test_helper_is_read_only(self):
        prompt = build_agent_system_prompt(Path("C:/app"), [], "memory", helper_mode=True)
        self.assertIn("tylko do odczytu", prompt)
        self.assertNotIn("TRYB WYKONAWCZY", prompt)

    def test_implementation_intent_detection(self):
        self.assertTrue(should_nudge_to_implement("Stwórz aplikację do monitorowania CPU", True))
        self.assertTrue(should_nudge_to_implement("Zacznijmy od zera, zbuduj projekt", True))
        self.assertFalse(should_nudge_to_implement("Wyjaśnij mi różnicę między RAM a VRAM", False))
        self.assertTrue(should_nudge_to_implement("Stwórz aplikację", False))


if __name__ == "__main__":
    unittest.main()


class HistoryCompactionTests(unittest.TestCase):
    def test_history_is_compacted_to_a_small_context_budget(self):
        from app.core.agent_prompt import compact_history_messages
        history = [
            {"role": "user", "content": "A" * 5000},
            {"role": "assistant", "content": "B" * 5000},
            {"role": "user", "content": "Najważniejsze: zacznij tworzyć aplikację."},
        ]
        compacted = compact_history_messages(history, max_messages=8, max_total_chars=2500, max_message_chars=1200)
        self.assertLessEqual(sum(len(item["content"]) for item in compacted), 2500)
        self.assertEqual(compacted[-1]["role"], "user")
        self.assertIn("zacznij tworzyć", compacted[-1]["content"])

    def test_contextual_start_from_zero_is_detected(self):
        from app.core.agent_prompt import should_nudge_to_implement
        self.assertTrue(should_nudge_to_implement("Nic nie ma, zaczynamy od zera", True))


class IntentBoundaryTests(unittest.TestCase):
    def test_general_project_question_does_not_force_implementation(self):
        self.assertFalse(should_nudge_to_implement("Co sądzisz o obecnym stanie projektu?"))
        self.assertFalse(should_nudge_to_implement("Co potrzebujemy na początek?"))

    def test_permission_to_supervise_is_not_a_coding_command(self):
        self.assertFalse(should_nudge_to_implement("Cały projekt będziesz ty tworzył, ja go będę tylko nadzorować"))


class CasualBuildIntentTests(unittest.TestCase):
    def test_polish_casual_app_request_is_conversation_only(self):
        self.assertFalse(should_nudge_to_implement("przydala mi sie aplikacja do monitorowania CPU i GPU"))

    def test_explicit_build_and_fix_commands_enable_coding(self):
        self.assertTrue(should_nudge_to_implement("Stwórz aplikację do monitorowania CPU"))
        self.assertTrue(should_nudge_to_implement("Napraw błąd w src/main.py"))

    def test_running_requires_an_explicit_run_command(self):
        self.assertFalse(should_allow_run("Sprawdź proszę logi"))
        self.assertFalse(should_allow_run("Jak uruchomić aplikację?"))
        self.assertFalse(should_allow_run("Czy wiesz, jak uruchomić testy?"))
        self.assertTrue(should_allow_run("Uruchom aplikację"))
        self.assertTrue(should_allow_run("Czy możesz uruchomić testy?"))

    def test_negative_instructions_do_not_trigger_writes_or_run(self):
        self.assertFalse(should_nudge_to_implement("Nie dodawaj jeszcze kodu, tylko opisz możliwości"))
        self.assertFalse(should_nudge_to_implement("Na razie nie zmieniaj plików"))
        self.assertFalse(should_allow_run("Nie uruchamiaj jeszcze programu"))
        self.assertFalse(should_allow_run("Nie odpalaj aplikacji"))

    def test_how_to_questions_do_not_trigger_implementation(self):
        self.assertFalse(should_nudge_to_implement("Jak naprawić ten błąd?"))
        self.assertFalse(should_nudge_to_implement("Czy wiesz, jak dodać logowanie?"))
        self.assertTrue(should_nudge_to_implement("Proszę naprawić błąd w src/main.py"))
        self.assertTrue(should_nudge_to_implement("Czy możesz dodać eksport PDF?"))


class ProjectFileListTests(unittest.TestCase):
    def test_gitignore_only_is_still_empty(self):
        from app.core.agent_prompt import meaningful_project_files
        self.assertEqual(meaningful_project_files([".gitignore", ".gitattributes", ".gitkeep"]), [])

    def test_real_source_files_remain_visible(self):
        from app.core.agent_prompt import meaningful_project_files
        self.assertEqual(meaningful_project_files([".gitignore", "src/main.py", "README.md"]), ["src/main.py", "README.md"])


class ExplicitCodeButtonPolicyTests(unittest.TestCase):
    def test_even_direct_build_word_does_not_enable_writes_without_code_button(self):
        prompt = build_agent_system_prompt(Path("C:/app"), [], "memory", build_mode=False)
        self.assertIn("przyciskiem 'Koduj'", prompt)
        self.assertIn("NIE twórz, nie modyfikuj ani nie usuwaj plików", prompt)

    def test_code_mode_enables_implementation(self):
        prompt = build_agent_system_prompt(Path("C:/app"), [], "memory", build_mode=True)
        self.assertIn("TRYB IMPLEMENTACJI", prompt)
