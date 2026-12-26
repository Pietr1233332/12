import tempfile
import unittest
from pathlib import Path

from app.core.attachments import read_project_file_content, read_selected_attachment, match_selected_attachment


class AttachmentTests(unittest.TestCase):
    def test_reads_an_explicitly_selected_file_outside_the_project(self):
        with tempfile.TemporaryDirectory() as temp:
            external = Path(temp) / "notes.txt"
            external.write_text("first line\nsecond line\nthird line", encoding="utf-8")
            selected = [(str(external), "preview")]
            result = read_selected_attachment(str(external), selected, start_line=2, max_lines=1)
            self.assertIn("second line", result)
            self.assertNotIn("third line", result)

    def test_refuses_arbitrary_unselected_paths(self):
        with tempfile.TemporaryDirectory() as temp:
            external = Path(temp) / "private.txt"
            external.write_text("secret", encoding="utf-8")
            result = read_selected_attachment(str(external), [])
            self.assertIn("Odmowa", result)

    def test_basename_match_must_be_unambiguous(self):
        with tempfile.TemporaryDirectory() as temp:
            a = Path(temp) / "a" / "same.txt"
            b = Path(temp) / "b" / "same.txt"
            a.parent.mkdir(); b.parent.mkdir()
            a.write_text("a", encoding="utf-8"); b.write_text("b", encoding="utf-8")
            selected = [(str(a), "a"), (str(b), "b")]
            self.assertIsNone(match_selected_attachment("same.txt", selected))

    def test_reads_log_files_as_text(self):
        with tempfile.TemporaryDirectory() as temp:
            external = Path(temp) / "run.log"
            external.write_text("ERROR: test failure", encoding="utf-8")
            selected = [(str(external), "preview")]
            result = read_selected_attachment(str(external), selected)
            self.assertIn("ERROR: test failure", result)

    def test_project_file_reader_reads_text_and_supported_documents(self):
        with tempfile.TemporaryDirectory() as temp:
            text_file = Path(temp) / "notes.md"
            text_file.write_text("## Plan\nPierwszy etap", encoding="utf-8")
            result = read_project_file_content(text_file)
            self.assertIn("Pierwszy etap", result)

    def test_project_file_reader_rejects_secret_files(self):
        with tempfile.TemporaryDirectory() as temp:
            secret = Path(temp) / ".env"
            secret.write_text("API_KEY=never-read", encoding="utf-8")
            result = read_project_file_content(secret)
            self.assertIn("Odmowa", result)
            self.assertNotIn("never-read", result)


if __name__ == "__main__":
    unittest.main()
