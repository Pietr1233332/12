import unittest

from app.core.preview_actions import (
    build_click_script,
    build_inspect_script,
    build_type_script,
)
from app.agent.ollama_client import TOOL_SCHEMAS


class PreviewActionTests(unittest.TestCase):
    def test_inspect_script_is_read_only_and_returns_dom_summary(self):
        script = build_inspect_script()
        self.assertIn("document.body", script)
        self.assertIn("interactiveElements", script)
        self.assertNotIn(".click()", script)
        self.assertNotIn("dispatchEvent", script)
        self.assertNotIn(".value", script)

    def test_click_selector_is_json_escaped(self):
        selector = 'button[data-label="a\\\"b"]'
        script = build_click_script(selector)
        self.assertIn("querySelector", script)
        self.assertIn("data-label", script)
        self.assertIn(".click()", script)

    def test_click_rejects_empty_or_long_selector(self):
        with self.assertRaises(ValueError):
            build_click_script(" ")
        with self.assertRaises(ValueError):
            build_click_script("x" * 501)

    def test_type_text_is_escaped_and_sensitive_fields_are_blocked(self):
        script = build_type_script("#name", "hello'; alert(1); //")
        self.assertIn("password", script)
        self.assertIn("file", script)
        self.assertIn("input", script)
        self.assertIn("dispatchEvent", script)
        self.assertNotIn("const value = 'hello'; alert(1)", script)

    def test_type_limits(self):
        with self.assertRaises(ValueError):
            build_type_script("#name", "x" * 5001)

    def test_preview_tools_are_registered_once(self):
        names = [item["function"]["name"] for item in TOOL_SCHEMAS]
        self.assertEqual(names.count("capture_preview_screenshot"), 1)
        self.assertEqual(names.count("inspect_preview"), 1)
        self.assertEqual(names.count("preview_click"), 1)
        self.assertEqual(names.count("preview_type"), 1)


if __name__ == "__main__":
    unittest.main()
