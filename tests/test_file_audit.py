import json
import tempfile
import unittest
from pathlib import Path

from app.core.file_audit import audit_project_files, audit_text_file


class FileAuditTests(unittest.TestCase):
    def test_python_syntax_valid_and_invalid(self):
        with tempfile.TemporaryDirectory() as temp:
            good = Path(temp) / "good.py"
            bad = Path(temp) / "bad.py"
            good.write_text("def hello():\n    return 'ok'\n", encoding="utf-8")
            bad.write_text("def broken(:\n    pass\n", encoding="utf-8")
            self.assertEqual(audit_text_file(good)[0], "poprawny składniowo")
            status, issues = audit_text_file(bad)
            self.assertEqual(status, "błąd składni")
            self.assertTrue(issues)

    def test_json_toml_and_xaml_are_parsed(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            files = {
                "settings.json": '{"name": "demo"}',
                "pyproject.toml": '[project]\nname = "demo"\n',
                "App.axaml": '<Application xmlns="https://github.com/avaloniaui"><Application.Styles /></Application>',
            }
            for name, content in files.items():
                path = root / name
                path.write_text(content, encoding="utf-8")
                self.assertEqual(audit_text_file(path)[0], "poprawny składniowo")

    def test_uncompiled_languages_are_not_reported_as_syntax_clean(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "Program.cs"
            path.write_text("class Program { static void Main() {} }", encoding="utf-8")
            status, issues = audit_text_file(path)
            self.assertEqual(status, "odczytano; bez kompilatora")
            self.assertTrue(issues)

    def test_project_audit_counts_errors_and_manual_inspection_separately(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "ok.py").write_text("print('ok')\n", encoding="utf-8")
            (root / "bad.json").write_text('{"oops": }', encoding="utf-8")
            (root / "Program.cs").write_text("class App {}", encoding="utf-8")
            report = audit_project_files(root)
            self.assertIn("poprawne parserem: 1", report)
            self.assertIn("błędy: 1", report)
            self.assertIn("wymagają ręcznej inspekcji/kompilatora: 1", report)


if __name__ == "__main__":
    unittest.main()
