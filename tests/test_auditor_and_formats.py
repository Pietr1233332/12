import tempfile
import unittest
import zipfile
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.core.attachments import read_attachment, read_project_file_content, read_selected_attachment


class ExpandedOfficeAttachmentTests(unittest.TestCase):
    def _zip(self, path: Path, files: dict[str, str]) -> None:
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, content in files.items():
                archive.writestr(name, content)

    def test_reads_ods_spreadsheet_content_without_extracting(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "sheets.ods"
            content = '''<?xml version="1.0"?><office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"><office:body><office:spreadsheet><table:table table:name="Dane"><table:table-row><table:table-cell><text:p>Nazwa</text:p></table:table-cell><table:table-cell><text:p>Wartość</text:p></table:table-cell></table:table-row><table:table-row><table:table-cell><text:p>CPU</text:p></table:table-cell><table:table-cell><text:p>75%</text:p></table:table-cell></table:table-row></table:table></office:spreadsheet></office:body></office:document-content>'''
            self._zip(path, {"mimetype": "application/vnd.oasis.opendocument.spreadsheet", "content.xml": content})
            result = read_attachment(path)
            self.assertIn("Arkusz: Dane", result)
            self.assertIn("CPU | 75%", result)

    def test_reads_odp_presentation_content_without_extracting(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "slides.odp"
            content = '''<?xml version="1.0"?><office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" xmlns:draw="urn:oasis:names:tc:opendocument:xmlns:drawing:1.0" xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"><office:body><office:presentation><draw:page><draw:frame><draw:text-box><text:p>Plan MVP</text:p></draw:text-box></draw:frame></draw:page></office:presentation></office:body></office:document-content>'''
            self._zip(path, {"mimetype": "application/vnd.oasis.opendocument.presentation", "content.xml": content})
            result = read_attachment(path)
            self.assertIn("Slajd 1", result)
            self.assertIn("Plan MVP", result)

    def test_reads_epub_spine_in_document_order(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "book.epub"
            container = '''<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf"/></rootfiles></container>'''
            package = '''<package><manifest><item id="chapter1" href="chapter1.xhtml"/></manifest><spine><itemref idref="chapter1"/></spine></package>'''
            chapter = "<html><body><h1>Rozdział pierwszy</h1><p>Treść książki.</p></body></html>"
            self._zip(path, {"META-INF/container.xml": container, "OEBPS/content.opf": package, "OEBPS/chapter1.xhtml": chapter})
            result = read_attachment(path)
            self.assertIn("Rozdział pierwszy", result)
            self.assertIn("Treść książki", result)

    def test_legacy_office_and_open_document_formats_are_listed(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "legacy.xls"
            path.write_bytes(b"fake xls payload")
            class FakeSheet:
                name = "System"
                nrows = 2
                ncols = 2
                def cell_value(self, row, col):
                    return [["Sensor", "Value"], ["CPU", 75]][row][col]
            class FakeWorkbook:
                def sheets(self):
                    return [FakeSheet()]
                def release_resources(self):
                    return None
            fake_xlrd = SimpleNamespace(open_workbook=lambda *args, **kwargs: FakeWorkbook())
            with patch.dict(sys.modules, {"xlrd": fake_xlrd}):
                result = read_attachment(path)
            self.assertIn("Arkusz: System", result)
            self.assertIn("CPU | 75", result)

    def test_project_reader_can_read_office_document_inside_project(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "sheets.ods"
            content = '''<?xml version="1.0"?><office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"><office:body><office:spreadsheet><table:table table:name="Spec"><table:table-row><table:table-cell><text:p>CPU</text:p></table:table-cell><table:table-cell><text:p>Monitor</text:p></table:table-cell></table:table-row></table:table></office:spreadsheet></office:body></office:document-content>'''
            self._zip(path, {"mimetype": "application/vnd.oasis.opendocument.spreadsheet", "content.xml": content})
            result = read_project_file_content(path)
            self.assertIn("Arkusz: Spec", result)
            self.assertIn("CPU | Monitor", result)

    def test_project_reader_rejects_secret_files_even_with_supported_suffix(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / ".env"
            path.write_text("TOKEN=not-for-agent", encoding="utf-8")
            result = read_project_file_content(path)
            self.assertIn("Odmowa", result)
            self.assertNotIn("not-for-agent", result)


class AuditorContextWiringTests(unittest.TestCase):
    def test_auditor_receives_main_helper_and_brainstorm_histories(self):
        main_source = Path("app/ui/main_window.py").read_text(encoding="utf-8")
        worker_source = Path("app/agent/auditor_worker.py").read_text(encoding="utf-8")
        self.assertIn("helper_history=self.helper_history", main_source)
        self.assertIn("self.helper_history = helper_history[-12:]", worker_source)
        self.assertIn("ROZMOWA POMOCNIKA", worker_source)
        self.assertIn("ROZMOWA GŁÓWNEGO AGENTA", worker_source)
        self.assertIn("HISTORIA WARSZTATU PROJEKTOWEGO", worker_source)

    def test_auditor_tools_are_read_only(self):
        source = Path("app/agent/auditor_worker.py").read_text(encoding="utf-8")
        self.assertIn("WYŁĄCZNIE W TRYBIE ODCZYTU", source)
        self.assertNotIn('"name": "write_project_file"', source)
        self.assertNotIn('"name": "run_project_command"', source)

    def test_auditor_has_project_syntax_and_attached_file_tools(self):
        source = Path("app/agent/auditor_worker.py").read_text(encoding="utf-8")
        self.assertIn('"name": "check_project_syntax"', source)
        self.assertIn('"name": "read_attached_file"', source)
        self.assertIn("audit_project_files(root", source)


if __name__ == "__main__":
    unittest.main()
