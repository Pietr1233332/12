from __future__ import annotations

import html
import json
import re
import sqlite3
import zipfile
from pathlib import Path, PurePosixPath
from typing import Iterable
import xml.etree.ElementTree as ET

from app.core.project import SENSITIVE_NAMES, SENSITIVE_SUFFIXES, TEXT_EXTENSIONS, TEXT_FILENAMES, is_supported_text_file

MAX_ATTACHMENT_BYTES = 25_000_000
MAX_ATTACHMENT_CHARS = 48_000
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff"}
OFFICE_ARCHIVE_SUFFIXES = {".docx", ".docm", ".xlsx", ".xls", ".xlsm", ".ods", ".pptx", ".pptm", ".odp", ".odt", ".epub"}
PROJECT_DOCUMENT_SUFFIXES = OFFICE_ARCHIVE_SUFFIXES | {".pdf", ".rtf", ".zip", ".db", ".sqlite", ".sqlite3"}


def _clip_chunks(chunks: list[str], max_chars: int = MAX_ATTACHMENT_CHARS) -> str:
    text = "\n\n".join(part for part in chunks if part)
    if len(text) > max_chars:
        return text[:max_chars] + "\n\n[Treść skrócona. Użyj odczytu fragmentami albo dołącz wybrane części pliku.]"
    return text


def _extract_pdf(path: Path) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError("Do odczytu PDF doinstaluj zależność pypdf: uruchom SETUP.bat.") from exc
    reader = PdfReader(str(path))
    chunks: list[str] = []
    for number, page in enumerate(reader.pages[:80], start=1):
        text = (page.extract_text() or "").strip()
        if text:
            chunks.append(f"[Strona {number}]\n{text}")
        if sum(map(len, chunks)) >= MAX_ATTACHMENT_CHARS:
            break
    return _clip_chunks(chunks) or "PDF nie zawiera możliwego do wyodrębnienia tekstu (może być skanem)."


def _extract_docx(path: Path) -> str:
    try:
        from docx import Document
    except ImportError as exc:
        raise RuntimeError("Do odczytu DOCX doinstaluj zależność python-docx: uruchom SETUP.bat.") from exc
    document = Document(str(path))
    chunks = [paragraph.text for paragraph in document.paragraphs if paragraph.text.strip()]
    for table_index, table in enumerate(document.tables, start=1):
        rows = [" | ".join(cell.text.replace("\n", " ") for cell in row.cells) for row in table.rows]
        if rows:
            chunks.append(f"[Tabela {table_index}]\n" + "\n".join(rows))
    return _clip_chunks(chunks)


def _extract_xlsx(path: Path) -> str:
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise RuntimeError("Do odczytu XLSX/XLSM doinstaluj openpyxl: uruchom SETUP.bat.") from exc
    workbook = load_workbook(path, read_only=True, data_only=True, keep_links=False)
    chunks: list[str] = []
    try:
        for sheet in workbook.worksheets[:30]:
            chunks.append(f"[Arkusz: {sheet.title} · {sheet.max_row} wierszy · {sheet.max_column} kolumn]")
            count = 0
            for row in sheet.iter_rows(values_only=True):
                values = ["" if value is None else str(value).replace("\n", " ")[:500] for value in row[:40]]
                if any(values):
                    chunks.append(" | ".join(values))
                count += 1
                if count >= 1500 or sum(map(len, chunks)) >= MAX_ATTACHMENT_CHARS:
                    chunks.append("[Arkusz skrócony do 1500 wierszy.]" if count >= 1500 else "[Dalsza część arkusza pominięta z powodu limitu tekstu.]")
                    break
            if sum(map(len, chunks)) >= MAX_ATTACHMENT_CHARS:
                break
    finally:
        workbook.close()
    return _clip_chunks(chunks)


def _extract_xls(path: Path) -> str:
    try:
        import xlrd
    except ImportError as exc:
        raise RuntimeError("Do odczytu starszych XLS doinstaluj xlrd: uruchom SETUP.bat.") from exc
    workbook = xlrd.open_workbook(str(path), on_demand=True)
    chunks: list[str] = []
    try:
        for sheet in workbook.sheets()[:30]:
            chunks.append(f"[Arkusz: {sheet.name} · {sheet.nrows} wierszy · {sheet.ncols} kolumn]")
            for row_index in range(min(sheet.nrows, 1500)):
                values = [str(sheet.cell_value(row_index, col)).replace("\n", " ")[:500] for col in range(min(sheet.ncols, 40))]
                if any(values):
                    chunks.append(" | ".join(values))
                if sum(map(len, chunks)) >= MAX_ATTACHMENT_CHARS:
                    chunks.append("[Arkusz skrócony z powodu limitu tekstu.]")
                    break
            if sum(map(len, chunks)) >= MAX_ATTACHMENT_CHARS:
                break
    finally:
        workbook.release_resources()
    return _clip_chunks(chunks)


def _extract_open_document_table(path: Path) -> str:
    """Extract ODS sheet rows directly from content.xml without unpacking to disk."""
    with zipfile.ZipFile(path) as archive:
        try:
            data = archive.read("content.xml")
        except KeyError as exc:
            raise ValueError("Nieprawidłowy ODS: brak content.xml.") from exc
    root = ET.fromstring(data)
    table_ns = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"
    text_ns = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
    chunks: list[str] = []
    for sheet in root.iter(table_ns + "table"):
        sheet_name = sheet.attrib.get(table_ns + "name", "Arkusz")
        chunks.append(f"[Arkusz: {sheet_name}]")
        row_count = 0
        for row in sheet.iter(table_ns + "table-row"):
            values: list[str] = []
            for cell in list(row):
                if cell.tag not in {table_ns + "table-cell", table_ns + "covered-table-cell"}:
                    continue
                paragraphs = ["".join(node.itertext()).strip() for node in cell.iter(text_ns + "p")]
                value = " ".join(part for part in paragraphs if part)
                if not value:
                    value = cell.attrib.get("{urn:oasis:names:tc:opendocument:xmlns:office:1.0}value", "")
                values.append(value[:500])
            if any(values):
                chunks.append(" | ".join(values[:40]))
            row_count += 1
            if row_count >= 1500 or sum(map(len, chunks)) >= MAX_ATTACHMENT_CHARS:
                chunks.append("[Arkusz skrócony do limitu 1500 wierszy/tekstu.]")
                break
        if sum(map(len, chunks)) >= MAX_ATTACHMENT_CHARS:
            break
    return _clip_chunks(chunks)


def _extract_open_document_presentation(path: Path) -> str:
    """Extract slide text from ODP content.xml without unpacking to disk."""
    with zipfile.ZipFile(path) as archive:
        try:
            data = archive.read("content.xml")
        except KeyError as exc:
            raise ValueError("Nieprawidłowy ODP: brak content.xml.") from exc
    root = ET.fromstring(data)
    draw_ns = "{urn:oasis:names:tc:opendocument:xmlns:drawing:1.0}"
    text_ns = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
    chunks: list[str] = []
    for slide_number, slide in enumerate(root.iter(draw_ns + "page"), start=1):
        chunks.append(f"[Slajd {slide_number}]")
        for node in list(slide.iter()):
            if node.tag in {text_ns + "p", text_ns + "h"}:
                value = "".join(node.itertext()).strip()
                if value:
                    chunks.append(value)
        if sum(map(len, chunks)) >= MAX_ATTACHMENT_CHARS:
            break
    return _clip_chunks(chunks) or "Prezentacja ODP nie zawiera wyodrębnialnego tekstu."


def _extract_epub(path: Path) -> str:
    """Extract EPUB reading order from container.xml/OPF without extracting files."""
    with zipfile.ZipFile(path) as archive:
        try:
            container = ET.fromstring(archive.read("META-INF/container.xml"))
            rootfile = next((node.attrib.get("full-path", "") for node in container.iter() if node.tag.endswith("rootfile")), "")
            if not rootfile:
                raise ValueError("Brak ścieżki package.opf w EPUB.")
            opf = ET.fromstring(archive.read(rootfile))
            base = PurePosixPath(rootfile).parent
            manifest = {}
            for item in opf.iter():
                if item.tag.endswith("item") and item.attrib.get("id") and item.attrib.get("href"):
                    manifest[item.attrib["id"]] = (base / item.attrib["href"]).as_posix()
            chunks: list[str] = []
            for itemref in (node for node in opf.iter() if node.tag.endswith("itemref")):
                item_path = manifest.get(itemref.attrib.get("idref", ""), "")
                if not item_path or ".." in PurePosixPath(item_path).parts:
                    continue
                try:
                    data = archive.read(item_path).decode("utf-8", errors="replace")
                except KeyError:
                    continue
                plain = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", " ", data, flags=re.I | re.S)
                plain = re.sub(r"<[^>]+>", " ", plain)
                plain = html.unescape(re.sub(r"\s+", " ", plain)).strip()
                if plain:
                    chunks.append(plain[:12000])
                if sum(map(len, chunks)) >= MAX_ATTACHMENT_CHARS:
                    break
            return _clip_chunks(chunks) or "EPUB nie zawiera możliwego do wyodrębnienia tekstu."
        except KeyError as exc:
            raise ValueError("Nieprawidłowy EPUB: brak wymaganych plików nawigacyjnych.") from exc


def _extract_pptx(path: Path) -> str:
    try:
        from pptx import Presentation
    except ImportError as exc:
        raise RuntimeError("Do odczytu PPTX doinstaluj python-pptx: uruchom SETUP.bat.") from exc
    presentation = Presentation(str(path))
    chunks: list[str] = []
    for slide_number, slide in enumerate(presentation.slides[:120], start=1):
        chunks.append(f"[Slajd {slide_number}]")
        for shape in slide.shapes:
            if getattr(shape, "has_text_frame", False):
                text = "\n".join(p.text for p in shape.text_frame.paragraphs if p.text.strip())
                if text:
                    chunks.append(text)
            if getattr(shape, "has_table", False):
                for row in shape.table.rows:
                    chunks.append(" | ".join(cell.text.replace("\n", " ") for cell in row.cells))
        if sum(map(len, chunks)) >= MAX_ATTACHMENT_CHARS:
            break
    return _clip_chunks(chunks) or "Prezentacja nie zawiera wyodrębnialnego tekstu."


def _extract_odt(path: Path) -> str:
    with zipfile.ZipFile(path) as archive:
        try:
            data = archive.read("content.xml")
        except KeyError as exc:
            raise ValueError("Nieprawidłowy plik ODT: brak content.xml.") from exc
    root = ET.fromstring(data)
    paragraphs: list[str] = []
    for element in root.iter():
        if element.tag.endswith(("}p", "}h")):
            value = "".join(element.itertext()).strip()
            if value:
                paragraphs.append(value)
    return _clip_chunks(paragraphs)


def _extract_rtf(path: Path) -> str:
    raw = path.read_bytes().decode("latin-1", errors="replace")
    raw = re.sub(r"\\'[0-9a-fA-F]{2}", lambda m: bytes([int(m.group(0)[2:], 16)]).decode("cp1252", errors="replace"), raw)
    raw = re.sub(r"\\u(-?\d+)\??", lambda m: chr(int(m.group(1)) % 65536), raw)
    raw = re.sub(r"\\(?:par|line)\b", "\n", raw)
    raw = re.sub(r"\\tab\b", "\t", raw)
    raw = re.sub(r"\\[a-zA-Z]+-?\d* ?", "", raw)
    raw = raw.replace("{", "").replace("}", "")
    raw = raw.replace("\\\\", "\\").replace("\\{", "{").replace("\\}", "}")
    return raw.strip()


def _extract_zip(path: Path) -> str:
    """Inspect an archive without extracting it; ignore unsafe paths and binary members."""
    supported = set(TEXT_EXTENSIONS) | OFFICE_ARCHIVE_SUFFIXES | {".pdf", ".rtf"}
    chunks: list[str] = []
    total_uncompressed = 0
    total_chars = 0
    with zipfile.ZipFile(path) as archive:
        members = archive.infolist()
        chunks.append(f"[Archiwum ZIP: {len(members)} wpisów; zawartość nie została rozpakowana na dysk.]")
        included = 0
        for info in members:
            if info.is_dir():
                continue
            member = PurePosixPath(info.filename)
            if member.is_absolute() or ".." in member.parts:
                continue
            name = member.name
            suffix = Path(name).suffix.casefold()
            if name.casefold() in SENSITIVE_NAMES or suffix in SENSITIVE_SUFFIXES:
                chunks.append(f"[Pominięto plik wrażliwy: {info.filename}]")
                continue
            if suffix not in supported and name.casefold() not in TEXT_FILENAMES:
                continue
            if info.file_size > 1_000_000 or info.compress_size and info.file_size / info.compress_size > 150:
                chunks.append(f"[Pominięto duży lub mocno skompresowany element: {info.filename}]")
                continue
            total_uncompressed += info.file_size
            if total_uncompressed > 8_000_000 or included >= 80:
                chunks.append("[Dalsza zawartość archiwum pominięta: limit analizy 8 MB / 80 plików.]")
                break
            try:
                data = archive.read(info)
                if suffix in OFFICE_ARCHIVE_SUFFIXES or suffix in {".pdf", ".rtf"}:
                    chunks.append(f"[Wpis archiwum: {info.filename} · {info.file_size} B; plik binarny/biurowy wymaga osobnego załączenia do pełnej analizy.]")
                else:
                    text = data.decode("utf-8-sig", errors="replace")
                    if "\ufffd" in text[:500] and not text.strip():
                        continue
                    chunk = f"[Plik: {info.filename}]\n{text[:12000]}"
                    chunks.append(chunk)
                    total_chars += len(chunk)
                included += 1
                if total_chars >= MAX_ATTACHMENT_CHARS:
                    chunks.append("[Dalsza zawartość archiwum pominięta z powodu limitu tekstu.]")
                    break
            except (KeyError, RuntimeError, OSError):
                continue
    return _clip_chunks(chunks)


def _extract_sqlite(path: Path) -> str:
    uri = path.resolve().as_uri() + "?mode=ro"
    chunks: list[str] = ["[Baza SQLite otwarta tylko do odczytu; dane rekordów nie są masowo eksportowane.]"]
    connection = sqlite3.connect(uri, uri=True, timeout=5)
    try:
        tables = connection.execute("SELECT name, type FROM sqlite_master WHERE type IN ('table','view') ORDER BY type, name").fetchall()
        for name, kind in tables[:80]:
            safe_name = str(name).replace('"', '""')
            chunks.append(f"[{kind.upper()}: {name}]")
            try:
                columns = connection.execute(f'PRAGMA table_info("{safe_name}")').fetchall()
                chunks.extend(f"- {col[1]}: {col[2] or 'typ nieokreślony'}" for col in columns)
            except sqlite3.Error as exc:
                chunks.append(f"[Nie udało się odczytać schematu: {exc}]")
    finally:
        connection.close()
    return _clip_chunks(chunks)


def read_attachment(path_value: str | Path, *, max_chars: int = MAX_ATTACHMENT_CHARS) -> str:
    """Read a user-selected attachment. Caller must enforce selected-file membership."""
    path = Path(path_value).expanduser().resolve()
    if not path.is_file():
        return f"Nie znaleziono załączonego pliku: {path}"
    if path.name.casefold() in SENSITIVE_NAMES or path.suffix.casefold() in SENSITIVE_SUFFIXES:
        return "Odmowa odczytu: plik wygląda na plik z sekretami lub kluczami."
    size = path.stat().st_size
    if size > MAX_ATTACHMENT_BYTES:
        return f"Plik przekracza limit odczytu {MAX_ATTACHMENT_BYTES // 1_000_000} MB. Wybierz mniejszy plik lub podziel go."
    suffix = path.suffix.casefold()
    if suffix == ".pdf":
        content = _extract_pdf(path)
    elif suffix in {".docx", ".docm"}:
        content = _extract_docx(path)
    elif suffix in {".xlsx", ".xlsm"}:
        content = _extract_xlsx(path)
    elif suffix == ".xls":
        content = _extract_xls(path)
    elif suffix == ".ods":
        content = _extract_open_document_table(path)
    elif suffix in {".pptx", ".pptm"}:
        content = _extract_pptx(path)
    elif suffix == ".odp":
        content = _extract_open_document_presentation(path)
    elif suffix == ".odt":
        content = _extract_odt(path)
    elif suffix == ".epub":
        content = _extract_epub(path)
    elif suffix == ".rtf":
        content = _extract_rtf(path)
    elif suffix == ".zip":
        content = _extract_zip(path)
    elif suffix in {".db", ".sqlite", ".sqlite3"}:
        content = _extract_sqlite(path)
    elif suffix in TEXT_EXTENSIONS or path.name.casefold() in TEXT_FILENAMES:
        content = path.read_text(encoding="utf-8-sig", errors="replace")
    else:
        supported = "kod/tekst, PDF, DOCX/DOCM, XLS/XLSX/XLSM, PPTX/PPTM, ODT/ODS/ODP, EPUB, RTF, ZIP i bazy SQLite."
        return f"Nieobsługiwany format załącznika: {suffix or '(bez rozszerzenia)'}. Obsługiwane: {supported}"
    if len(content) > max_chars:
        content = content[:max_chars] + "\n\n[Treść skrócona. Użyj odczytu fragmentami lub dołącz mniejszą część pliku.]"
    return f"PLIK: {path.name}\nŚCIEŻKA: {path}\n\n{content}"



def read_project_file_content(path_value: str | Path, *, max_chars: int = 24_000) -> str:
    """Read a safe text or document file already inside the opened project.

    The caller must resolve and constrain the path to the project root first.
    Office/PDF/archive/database formats are extracted read-only; images are
    routed through the explicit attachment flow so they reach vision models.
    """
    path = Path(path_value).expanduser().resolve()
    if not path.is_file():
        return f"Nie znaleziono pliku projektu: {path.name}"
    if path.name.casefold() in SENSITIVE_NAMES or path.suffix.casefold() in SENSITIVE_SUFFIXES:
        return "Odmowa odczytu: plik wygląda na plik z sekretami lub kluczami."
    try:
        size = path.stat().st_size
    except OSError as exc:
        return f"Błąd odczytu metadanych pliku: {exc}"
    if size > MAX_ATTACHMENT_BYTES:
        return f"Plik przekracza limit odczytu {MAX_ATTACHMENT_BYTES // 1_000_000} MB."
    if is_supported_text_file(path):
        if size > 5_000_000:
            return "Plik tekstowy przekracza limit 5 MB. Użyj wyszukiwania lub podziel go na fragmenty."
        try:
            text = path.read_text(encoding="utf-8-sig", errors="replace")
        except OSError as exc:
            return f"Błąd odczytu pliku: {exc}"
        if len(text) > max_chars:
            text = text[:max_chars] + "\n\n[Treść skrócona; odczytaj plik w mniejszych zakresach.]"
        return f"PLIK: {path.name}\nŚCIEŻKA: {path}\n\n{text}"
    if path.suffix.casefold() in IMAGE_EXTENSIONS:
        return (
            f"Plik `{path.name}` jest obrazem. Aby model mógł go zobaczyć, dodaj go przyciskiem „＋ Pliki” "
            "do bieżącej wiadomości; wtedy obraz zostanie przekazany modelowi vision, jeśli obsługuje obrazy."
        )
    if path.suffix.casefold() in PROJECT_DOCUMENT_SUFFIXES:
        try:
            return read_attachment(path, max_chars=max_chars)
        except Exception as exc:
            return f"Nie udało się odczytać dokumentu `{path.name}`: {exc}"
    return (
        f"Nieobsługiwany format pliku projektu: {path.suffix or '(bez rozszerzenia)'}. "
        "Obsługiwane dokumenty: PDF, DOCX/DOCM, XLS/XLSX/XLSM, PPTX/PPTM, ODT/ODS/ODP, EPUB, RTF, ZIP i SQLite."
    )

def load_attachment_preview(path_value: str | Path, *, max_chars: int = 8000) -> str:
    """Create a compact initial attachment preview; full text remains available to the read tool."""
    path = Path(path_value).expanduser().resolve()
    if not path.is_file():
        return f"[Nie udało się odczytać pliku: nie znaleziono {path}]"
    if path.name.casefold() in SENSITIVE_NAMES or path.suffix.casefold() in SENSITIVE_SUFFIXES:
        return "[Pominięto plik wyglądający na plik z sekretami lub kluczami.]"
    if path.suffix.casefold() in IMAGE_EXTENSIONS:
        return "__IMAGE_FILE__"
    try:
        return read_attachment(path, max_chars=max_chars)
    except Exception as exc:
        return f"[Nie udało się przygotować podglądu pliku: {exc}]"


def encode_image_for_vision(path_value: str | Path, *, max_side: int = 2048) -> bytes:
    """Normalize common image formats to JPEG/PNG bytes suitable for local vision models."""
    path = Path(path_value).expanduser().resolve()
    try:
        from PIL import Image, ImageOps
    except ImportError as exc:
        raise RuntimeError("Do obsługi dodatkowych formatów obrazów doinstaluj Pillow: uruchom SETUP.bat.") from exc
    with Image.open(path) as source:
        image = ImageOps.exif_transpose(source)
        if getattr(image, "is_animated", False):
            image.seek(0)
        image.thumbnail((max_side, max_side))
        if image.mode in ("RGBA", "LA"):
            background = Image.new("RGB", image.size, (255, 255, 255))
            alpha = image.getchannel("A")
            background.paste(image.convert("RGB"), mask=alpha)
            image = background
        else:
            image = image.convert("RGB")
        from io import BytesIO
        buffer = BytesIO()
        image.save(buffer, format="JPEG", quality=88, optimize=True)
        return buffer.getvalue()


def match_selected_attachment(requested: str, selected: Iterable[tuple[str, str]]) -> Path | None:
    """Resolve only among files explicitly selected by the user for this task."""
    requested_path = Path(requested).expanduser()
    try:
        requested_resolved = requested_path.resolve()
    except OSError:
        requested_resolved = requested_path
    matches: list[Path] = []
    for filename, _content in selected:
        candidate = Path(filename).expanduser()
        try:
            resolved = candidate.resolve()
        except OSError:
            resolved = candidate
        if resolved == requested_resolved:
            return resolved
        if candidate.name.casefold() == requested_path.name.casefold():
            matches.append(resolved)
    if len(matches) == 1:
        return matches[0]
    return None


def read_selected_attachment(
    requested: str,
    selected: Iterable[tuple[str, str]],
    *,
    start_line: int = 1,
    max_lines: int = 180,
    max_chars: int = 24_000,
) -> str:
    """Read only a file explicitly selected by the user, including files outside the project."""
    path = match_selected_attachment(requested, selected)
    if path is None:
        return "Odmowa: agent może odczytywać wyłącznie pliki jawnie dołączone przez użytkownika."
    content = read_attachment(path, max_chars=max_chars)
    body = content.split("\n\n", 1)[1] if "\n\n" in content else content
    lines = body.splitlines()
    first = max(1, int(start_line))
    count = max(1, min(500, int(max_lines)))
    excerpt = lines[first - 1:first - 1 + count]
    if not excerpt:
        return f"Plik {path.name} nie zawiera treści od linii {first}."
    suffix = f"\n[Pokazano linie {first}–{first + len(excerpt) - 1} z {len(lines)}.]"
    return f"PLIK: {path.name}\nŚCIEŻKA: {path}\n" + "\n".join(excerpt)[:max_chars] + suffix
