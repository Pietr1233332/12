import json
import unittest
from unittest.mock import patch

from app.agent.ollama_client import OllamaClient, TOOL_SCHEMAS, tools_for_agent


class FakeResponse:
    status_code = 200
    text = ""

    def __init__(self, chunks):
        self._chunks = chunks

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def iter_lines(self, decode_unicode=True):
        for item in self._chunks:
            yield json.dumps(item).encode("utf-8")


class OllamaClientTests(unittest.TestCase):
    @patch("app.agent.ollama_client.requests.post")
    def test_stream_preserves_tool_calls_thinking_and_usage(self, post):
        post.return_value = FakeResponse([
            {"message": {"role": "assistant", "thinking": "wybieram narzędzie", "tool_calls": [
                {"type": "function", "function": {"name": "list_project_files", "arguments": {}}}
            ]}, "done": False},
            {"message": {"role": "assistant", "content": "Kontynuuję."}, "done": True,
             "done_reason": "stop", "prompt_eval_count": 123, "eval_count": 9},
        ])
        tokens = []
        usage = []
        result = OllamaClient().chat(
            "qwen3.5:9b", [{"role": "user", "content": "Sprawdź projekt"}],
            tools=TOOL_SCHEMAS, think=True, on_token=tokens.append, on_usage=usage.append,
        )
        self.assertEqual(result["content"], "Kontynuuję.")
        self.assertIn("wybieram narzędzie", result["thinking"])
        self.assertEqual(result["tool_calls"][0]["function"]["name"], "list_project_files")
        self.assertEqual(tokens, ["Kontynuuję."])
        self.assertEqual(usage, [{"prompt_tokens": 123, "completion_tokens": 9}])
        self.assertEqual(result["done_reason"], "stop")

    def test_batch_write_tool_is_declared(self):
        names = {tool["function"]["name"] for tool in TOOL_SCHEMAS}
        self.assertIn("write_project_files", names)
        by_name = {tool["function"]["name"]: tool["function"]["description"] for tool in TOOL_SCHEMAS}
        self.assertIn("bez okna diff", by_name["write_project_file"].lower())
        self.assertIn("automatycznie", by_name["write_project_files"].lower())

    def test_thinking_enabled_for_boolean_capability(self):
        value, note = OllamaClient.select_thinking_value({"values": [False, True], "default": False})
        self.assertIs(value, True)
        self.assertIn("włączony", note)

    def test_thinking_uses_highest_advertised_named_level(self):
        value, _note = OllamaClient.select_thinking_value({"values": ["low", "medium", "high"], "default": "low"})
        self.assertEqual(value, "high")

    def test_unsupported_thinking_is_omitted_not_false(self):
        value, note = OllamaClient.select_thinking_value({"values": [False], "default": False})
        self.assertIsNone(value)
        self.assertIn("pominięty", note)

    def test_missing_thinking_metadata_is_omitted(self):
        value, _note = OllamaClient.select_thinking_value({})
        self.assertIsNone(value)

    @patch("app.agent.ollama_client.requests.post")
    def test_chat_sends_think_true_for_qwen35_setting(self, post):
        post.return_value = FakeResponse([
            {"message": {"content": "ok"}, "done": True, "prompt_eval_count": 2, "eval_count": 1}
        ])
        client = OllamaClient()
        # Avoid requiring a live /api/show endpoint in this test: family fallback is true.
        with patch.object(client, "show_model", return_value={}):
            think_value, _note = client.thinking_setting("qwen3.5:9b")
        client.chat("qwen3.5:9b", [{"role": "user", "content": "test"}], think=think_value)
        self.assertIs(post.call_args.kwargs["json"].get("think"), True)

    @patch("app.agent.ollama_client.requests.post")
    def test_chat_omits_num_predict_when_not_requested(self, post):
        post.return_value = FakeResponse([
            {"message": {"content": "odpowiedź bez limitu aplikacji"}, "done": True,
             "prompt_eval_count": 4, "eval_count": 1200}
        ])
        result = OllamaClient().chat(
            "qwen3.5:9b", [{"role": "user", "content": "Dokończ analizę"}],
            think=True, request_timeout=165, read_timeout=45,
        )
        payload = post.call_args.kwargs["json"]
        self.assertNotIn("num_predict", payload["options"])
        self.assertEqual(result["content"], "odpowiedź bez limitu aplikacji")

    @patch("app.agent.ollama_client.requests.post")
    def test_chat_omits_think_property_when_none(self, post):
        post.return_value = FakeResponse([
            {"message": {"content": "ok"}, "done": True, "prompt_eval_count": 2, "eval_count": 1}
        ])
        OllamaClient().chat("helper-model", [{"role": "user", "content": "test"}], think=None)
        payload = post.call_args.kwargs["json"]
        self.assertNotIn("think", payload)

    def test_send_mode_never_exposes_file_write_or_run_tools(self):
        names = {tool["function"]["name"] for tool in tools_for_agent(build_mode=False, run_mode=False)}
        self.assertIn("read_project_file", names)
        self.assertIn("read_attached_file", names)
        self.assertNotIn("write_project_file", names)
        self.assertNotIn("write_project_files", names)
        self.assertNotIn("run_project_command", names)

    def test_code_mode_exposes_write_tools_but_not_run_without_separate_request(self):
        names = {tool["function"]["name"] for tool in tools_for_agent(build_mode=True, run_mode=False)}
        self.assertIn("write_project_file", names)
        self.assertIn("write_project_files", names)
        self.assertNotIn("run_project_command", names)

    def test_run_tool_is_added_only_when_run_mode_is_explicit(self):
        names = {tool["function"]["name"] for tool in tools_for_agent(build_mode=False, run_mode=True)}
        self.assertIn("run_project_command", names)
        self.assertNotIn("write_project_file", names)

    def test_helper_has_no_tools(self):
        self.assertEqual(tools_for_agent(build_mode=True, run_mode=True, helper_mode=True), [])


if __name__ == "__main__":
    unittest.main()


class ThinkingCompatibilityTests(unittest.TestCase):
    @patch.object(OllamaClient, "show_model")
    def test_qwen35_forces_thinking_when_metadata_is_missing(self, show_model):
        show_model.return_value = {"details": {"family": "qwen35"}}
        value, note = OllamaClient().thinking_setting("qwen3.5:9b")
        self.assertIs(value, True)
        self.assertIn("Qwen3.5", note)

    @patch.object(OllamaClient, "show_model")
    def test_qwen35_forces_thinking_when_show_endpoint_fails(self, show_model):
        from app.agent.ollama_client import OllamaError
        show_model.side_effect = OllamaError("no thinking metadata")
        value, _note = OllamaClient().thinking_setting("qwen3.5:9b")
        self.assertIs(value, True)

    @patch.object(OllamaClient, "show_model")
    def test_qwen35_overrides_incomplete_or_contradictory_false_metadata(self, show_model):
        show_model.return_value = {"thinking": {"values": [False], "default": False}}
        value, _note = OllamaClient().thinking_setting("qwen3.5:9b")
        self.assertIs(value, True)

    @patch.object(OllamaClient, "show_model")
    def test_non_qwen_model_does_not_receive_speculative_thinking(self, show_model):
        show_model.return_value = {"details": {"family": "qwen2"}}
        value, _note = OllamaClient().thinking_setting("qwen2.5-coder:7b")
        self.assertIsNone(value)

    @patch("app.agent.ollama_client.requests.post")
    def test_brainstorm_limits_output_and_request_timeout(self, post):
        post.return_value = FakeResponse([
            {"message": {"content": "wynik"}, "done": True, "prompt_eval_count": 20, "eval_count": 4}
        ])
        OllamaClient().chat(
            "qwen2.5-coder:7b", [{"role": "user", "content": "analiza"}],
            num_ctx=4096, num_predict=640, request_timeout=120, read_timeout=45, think=None,
        )
        self.assertEqual(post.call_args.kwargs["json"]["options"]["num_predict"], 640)
        self.assertEqual(post.call_args.kwargs["timeout"], (10, 45))


class ThinkingCapabilitiesTests(unittest.TestCase):
    @patch.object(OllamaClient, "show_model")
    def test_qwen35_keeps_thinking_even_if_metadata_reports_false(self, show_model):
        show_model.return_value = {"thinking": {"values": [False], "default": False}}
        value, note = OllamaClient().thinking_setting("qwen3.5:9b")
        self.assertIs(value, True)
        self.assertIn("Qwen3.5", note)

    @patch.object(OllamaClient, "show_model")
    def test_other_model_uses_thinking_capability_metadata(self, show_model):
        show_model.return_value = {"capabilities": ["completion", "tools", "thinking"]}
        value, note = OllamaClient().thinking_setting("qwen3:8b")
        self.assertIs(value, True)
        self.assertIn("capability", note)

    @patch.object(OllamaClient, "show_model")
    def test_other_model_without_thinking_capability_omits_parameter(self, show_model):
        show_model.return_value = {"capabilities": ["completion", "tools"]}
        value, _note = OllamaClient().thinking_setting("qwen2.5-coder:7b")
        self.assertIsNone(value)
