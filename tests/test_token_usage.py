import tempfile
import unittest
from pathlib import Path

from app.core.token_usage import TokenUsageStore


class TokenUsageTests(unittest.TestCase):
    def test_tracks_global_and_project_totals_persistently(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "project"
            root.mkdir()
            store = TokenUsageStore(Path(temp) / "studio" / "usage.sqlite")
            store.record(root, "qwen3.5:9b", 120, 45)
            store.record(root, "qwen3.5:4b", 20, 5)
            store.record(None, "qwen2.5-coder:7b", 7, 3)

            global_stats = store.global_totals()
            project_stats = store.project_totals(root)
            self.assertEqual(global_stats["prompt"], 147)
            self.assertEqual(global_stats["completion"], 53)
            self.assertEqual(global_stats["total"], 200)
            self.assertEqual(global_stats["requests"], 3)
            self.assertEqual(project_stats["total"], 190)
            self.assertEqual(project_stats["requests"], 2)

            reopened = TokenUsageStore(Path(temp) / "studio" / "usage.sqlite")
            self.assertEqual(reopened.global_totals()["total"], 200)


if __name__ == "__main__":
    unittest.main()
