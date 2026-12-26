import json
import unittest
from unittest.mock import patch

from app.agent.ollama_client import OllamaClient


class FakeResponse:
    status_code = 200
    text = ""

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def iter_lines(self, decode_unicode=True):
        chunks = [
            {"message": {"content": "ok"}, "done": False},
            {"message": {}, "done": True, "prompt_eval_count": 123, "eval_count": 17},
        ]
        for chunk in chunks:
            yield json.dumps(chunk)


class OllamaUsageTests(unittest.TestCase):
    def test_reports_final_prompt_and_completion_token_counts(self):
        received = []
        with patch("app.agent.ollama_client.requests.post", return_value=FakeResponse()):
            result = OllamaClient().chat(
                "qwen3.5:9b", [{"role": "user", "content": "test"}],
                on_usage=received.append,
            )
        self.assertEqual(result["content"], "ok")
        self.assertEqual(received, [{"prompt_tokens": 123, "completion_tokens": 17}])


if __name__ == "__main__":
    unittest.main()
