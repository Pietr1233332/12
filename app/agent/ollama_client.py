from __future__ import annotations

import json
import time
from typing import Any, Callable

import requests


class OllamaError(RuntimeError):
    pass


class OllamaClient:
    def __init__(self, base_url: str = "http://127.0.0.1:11434", timeout: int = 600) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._show_cache: dict[str, dict[str, Any]] = {}

    def list_models(self) -> list[str]:
        try:
            response = requests.get(f"{self.base_url}/api/tags", timeout=8)
            response.raise_for_status()
            return sorted(item.get("name", "") for item in response.json().get("models", []) if item.get("name"))
        except requests.ConnectionError as exc:
            raise OllamaError(f"Nie można połączyć się z Ollama pod adresem {self.base_url}. Uruchom Ollama i sprawdź adres w ustawieniach.") from exc
        except requests.Timeout as exc:
            raise OllamaError("Ollama nie odpowiada na /api/tags. Sprawdź, czy usługa działa.") from exc
        except requests.RequestException as exc:
            raise OllamaError(f"Nie udało się pobrać listy modeli z Ollama: {exc}") from exc

    def show_model(self, model: str, refresh: bool = False) -> dict[str, Any]:
        """Return Ollama /api/show metadata, cached for this client instance."""
        if not refresh and model in self._show_cache:
            return dict(self._show_cache[model])
        try:
            response = requests.post(
                f"{self.base_url}/api/show",
                json={"model": model},
                timeout=20,
            )
            response.raise_for_status()
            data = response.json()
            if not isinstance(data, dict):
                raise OllamaError("Nieprawidłowa odpowiedź Ollama /api/show.")
            self._show_cache[model] = data
            return dict(data)
        except requests.RequestException as exc:
            raise OllamaError(f"Nie udało się odczytać możliwości modelu {model} z Ollama /api/show: {exc}") from exc
        except ValueError as exc:
            raise OllamaError(f"Ollama zwróciła nieprawidłowe metadane modelu {model}.") from exc

    @staticmethod
    def select_thinking_value(metadata: dict[str, Any] | None) -> tuple[bool | str | None, str]:
        """Select an enabled value only when /api/show explicitly advertises thinking support.

        None means omit the `think` property entirely (not `false`), which is required
        for helper models and older model templates that do not expose this capability.
        """
        if not isinstance(metadata, dict):
            return None, "brak metadanych thinking — parametr pominięty"
        values = metadata.get("values")
        if not isinstance(values, list) or not values:
            return None, "model nie deklaruje sterowania thinking — parametr pominięty"
        if values == [False] or (False in values and True not in values and not any(isinstance(v, str) for v in values)):
            return None, "model nie obsługuje thinking — parametr pominięty"
        if True in values:
            return True, "thinking włączony (true)"
        string_values = [value for value in values if isinstance(value, str) and value.strip()]
        if string_values:
            # Pick the strongest advertised level, while respecting the model's exact names.
            for preferred in ("max", "high", "medium", "low"):
                if preferred in string_values:
                    return preferred, f"thinking włączony ({preferred})"
            default = metadata.get("default")
            if isinstance(default, str) and default in string_values:
                return default, f"thinking włączony ({default}, domyślny poziom modelu)"
            return string_values[-1], f"thinking włączony ({string_values[-1]})"
        return None, "model nie deklaruje aktywnego trybu thinking — parametr pominięty"

    def thinking_setting(self, model: str, refresh: bool = False) -> tuple[bool | str | None, str]:
        """Detect thinking per model without sending unsupported parameters.

        Qwen3.5 is a thinking-capable family; keep Thinking enabled for it even if
        an Ollama build returns incomplete or contradictory /api/show metadata.
        Other models receive `think` only when their model metadata advertises it.
        """
        model_key = (model or "").casefold().split(":", 1)[0]
        if model_key == "qwen3.5":
            try:
                data = self.show_model(model, refresh=refresh)
                metadata = data.get("thinking")
                value, note = self.select_thinking_value(metadata)
                if value is not None:
                    return value, note
                capabilities = data.get("capabilities")
                if isinstance(capabilities, list) and "thinking" in [str(item).casefold() for item in capabilities]:
                    return True, "Qwen3.5: Thinking włączony na podstawie capabilities"
                return True, "Qwen3.5: Thinking wymuszony dla obsługującej go rodziny modelu"
            except OllamaError as exc:
                return True, f"Qwen3.5: Thinking wymuszony (nie udało się pobrać /api/show: {exc})"

        try:
            data = self.show_model(model, refresh=refresh)
        except OllamaError as exc:
            return None, f"nie udało się sprawdzić thinking ({exc}); parametr pominięty"

        metadata = data.get("thinking")
        value, note = self.select_thinking_value(metadata)
        if value is not None:
            return value, note
        capabilities = data.get("capabilities")
        if isinstance(capabilities, list) and "thinking" in [str(item).casefold() for item in capabilities]:
            return True, "thinking włączony (model deklaruje capability 'thinking')"
        return None, note

    def chat(
        self,
        model: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        keep_alive: str | int = "5m",
        num_ctx: int = 8192,
        think: bool | str | None = None,
        on_token: Callable[[str], None] | None = None,
        cancel_check: Callable[[], bool] | None = None,
        on_usage: Callable[[dict[str, int]], None] | None = None,
        num_predict: int | None = None,
        request_timeout: int | None = None,
        read_timeout: int | None = None,
        on_thinking_progress: Callable[[int], None] | None = None,
    ) -> dict[str, Any]:
        options: dict[str, Any] = {"num_ctx": int(num_ctx), "temperature": 0.25}
        if num_predict is not None:
            options["num_predict"] = max(1, int(num_predict))
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "stream": True,
            "keep_alive": keep_alive,
            "options": options,
        }
        # `think` is omitted entirely when the model does not advertise support.
        # This avoids compatibility errors in helper/brainstorm models.
        if think is not None:
            payload["think"] = think
        if tools:
            payload["tools"] = tools
        content_parts: list[str] = []
        thinking_parts: list[str] = []
        tool_calls: list[dict[str, Any]] = []
        usage = {"prompt_tokens": 0, "completion_tokens": 0}
        done_reason = ""
        started_at = time.monotonic()
        total_timeout = max(10, int(request_timeout or self.timeout))
        idle_timeout = max(5, int(read_timeout or self.timeout))
        last_thinking_report = 0
        thinking_char_count = 0
        try:
            with requests.post(
                f"{self.base_url}/api/chat",
                json=payload,
                stream=True,
                timeout=(10, idle_timeout),
            ) as response:
                if response.status_code == 404:
                    raise OllamaError("Nie znaleziono endpointu Ollama. Zaktualizuj Ollama do aktualnej wersji.")
                if response.status_code >= 400:
                    try:
                        detail = response.json().get("error", response.text)
                    except Exception:
                        detail = response.text
                    raise OllamaError(str(detail))
                for raw_line in response.iter_lines(decode_unicode=True):
                    if cancel_check and cancel_check():
                        raise OllamaError("Przerwano na żądanie użytkownika.")
                    if time.monotonic() - started_at > total_timeout:
                        raise OllamaError(f"Przekroczono limit czasu generowania ({total_timeout} s) dla modelu {model}. Przerwano, aby zwolnić GPU.")
                    if not raw_line:
                        continue
                    try:
                        chunk = json.loads(raw_line)
                    except json.JSONDecodeError:
                        continue
                    if chunk.get("error"):
                        raise OllamaError(str(chunk["error"]))
                    message = chunk.get("message") or {}
                    thinking = message.get("thinking") or ""
                    if thinking:
                        # Preserve internally for Ollama tool-call continuation, but never
                        # display hidden reasoning text. Only report an opaque progress count.
                        thinking_parts.append(thinking)
                        thinking_char_count += len(thinking)
                        if on_thinking_progress and thinking_char_count - last_thinking_report >= 512:
                            last_thinking_report = thinking_char_count
                            on_thinking_progress(thinking_char_count)
                    token = message.get("content") or ""
                    if token:
                        content_parts.append(token)
                        if on_token:
                            on_token(token)
                    chunk_calls = message.get("tool_calls") or []
                    if chunk_calls:
                        tool_calls.extend(chunk_calls)
                    if chunk.get("done"):
                        usage["prompt_tokens"] = int(chunk.get("prompt_eval_count") or 0)
                        usage["completion_tokens"] = int(chunk.get("eval_count") or 0)
                        done_reason = str(chunk.get("done_reason") or "")
                        break
        except requests.ConnectionError as exc:
            raise OllamaError("Nie można połączyć się z Ollama (127.0.0.1:11434). Uruchom Ollama i sprawdź, czy model jest zainstalowany.") from exc
        except requests.Timeout as exc:
            raise OllamaError(
                f"Model {model} nie wysłał kolejnego fragmentu w limicie czasu bezczynności ({idle_timeout} s). "
                "Strumień został zamknięty, aby zakończyć zawieszoną rundę i zwolnić zasoby."
            ) from exc
        except requests.RequestException as exc:
            raise OllamaError(f"Błąd komunikacji z Ollama: {exc}") from exc
        if on_usage:
            on_usage(usage)
        result: dict[str, Any] = {
            "role": "assistant",
            "content": "".join(content_parts),
            "tool_calls": tool_calls,
        }
        if thinking_parts:
            result["thinking"] = "".join(thinking_parts)
        if done_reason:
            result["done_reason"] = done_reason
        return result


TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "list_project_files",
            "description": "Pokaż pliki projektu. Katalogi .venv, node_modules, cache i modele są pomijane.",
            "parameters": {"type": "object", "properties": {"subpath": {"type": "string", "description": "Opcjonalny katalog względny"}}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_project_file",
            "description": "Odczytaj plik z projektu: tekst/kod/XAML oraz PDF, DOCX/DOCM, XLS/XLSX/XLSM, PPTX/PPTM, ODT/ODS/ODP, EPUB, RTF, ZIP i schemat SQLite. Ścieżka musi być względna względem projektu. Dla dużych treści użyj start_line i max_lines.",
            "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "start_line": {"type": "integer"}, "max_lines": {"type": "integer"}}, "required": ["path"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_project_text",
            "description": "Wyszukaj tekst w plikach projektu.",
            "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_project_file",
            "description": "Utwórz lub zmień plik w projekcie w zadaniu rozpoczętym przyciskiem 'Koduj'. Zapis wykonuje się bez okna diff; aplikacja pokaże w czacie ścieżkę edytowanego pliku i automatycznie zapisze kopię poprzedniej wersji w .agent/backups.",
            "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}, "reason": {"type": "string"}}, "required": ["path", "content", "reason"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_project_files",
            "description": "Utwórz lub zmień kilka plików projektu w jednym kroku w zadaniu rozpoczętym przyciskiem 'Koduj'. Zalecane do budowania aplikacji od zera lub spójnego MVP. Przekaż maksymalnie 12 plików. Nie ma okna diff ani dodatkowej akceptacji zapisu: aplikacja pokaże w czacie każdy edytowany plik i automatycznie zabezpieczy poprzednie wersje w .agent/backups.",
            "parameters": {
                "type": "object",
                "properties": {
                    "reason": {"type": "string", "description": "Krótki powód przygotowania zestawu plików"},
                    "files": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": 12,
                        "items": {
                            "type": "object",
                            "properties": {
                                "path": {"type": "string", "description": "Ścieżka względna względem katalogu projektu"},
                                "content": {"type": "string", "description": "Pełna treść pliku UTF-8"}
                            },
                            "required": ["path", "content"]
                        }
                    }
                },
                "required": ["reason", "files"]
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_attached_file",
            "description": "Odczytaj pełniejszą treść jawnie załączonego pliku spoza projektu. Obsługiwane: kod/tekst, PDF, DOCX/DOCM, XLS/XLSX/XLSM, PPTX/PPTM, ODT/ODS/ODP, EPUB, RTF, ZIP i SQLite. Nie odczytuj innych ścieżek z dysku.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Pełna ścieżka lub jednoznaczna nazwa pliku z listy załączników użytkownika"},
                    "start_line": {"type": "integer", "minimum": 1},
                    "max_lines": {"type": "integer", "minimum": 1, "maximum": 300}
                },
                "required": ["path"]
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "ask_helper_agent",
            "description": "Poproś drugi, lokalny model o niezależną analizę problemu lub kodu. Pomocnik działa tylko do odczytu. Modele są przełączane sekwencyjnie, aby ograniczyć zużycie VRAM.",
            "parameters": {"type": "object", "properties": {"question": {"type": "string"}}, "required": ["question"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_project_command",
            "description": "Uruchom polecenie w katalogu projektu tylko wtedy, gdy bieżąca wiadomość użytkownika wyraźnie zawiera polecenie uruchomienia, przełącznik Uruchamianie jest ON i użytkownik potwierdzi dokładną komendę. Nie uruchamiaj samoczynnie po zapisie plików.",
            "parameters": {"type": "object", "properties": {"command": {"type": "string"}, "reason": {"type": "string"}}, "required": ["command", "reason"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "capture_preview_screenshot",
            "description": "Wykonaj zrzut aktualnego podglądu Chromium i przekaż go modelowi jako obraz do analizy wizualnej. Operacja tylko do odczytu; maksymalnie dwa zrzuty na zadanie.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "inspect_preview",
            "description": "Odczytaj stan aktualnie otwartej strony w osadzonym podglądzie: tytuł, URL, widoczny tekst oraz listę elementów interaktywnych. Narzędzie tylko do odczytu.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "preview_click",
            "description": "Kliknij element strony przez selektor CSS. Dostępne tylko, gdy użytkownik jawnie włączy sterowanie podglądem. Używaj selektorów podanych przez inspect_preview.",
            "parameters": {"type": "object", "properties": {"selector": {"type": "string", "description": "Selektor CSS elementu do kliknięcia"}}, "required": ["selector"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "preview_type",
            "description": "Wpisz tekst do pola input, textarea lub contenteditable w podglądzie. Dostępne tylko, gdy użytkownik jawnie włączy sterowanie podglądem. Pola haseł i plików są zablokowane.",
            "parameters": {"type": "object", "properties": {"selector": {"type": "string"}, "text": {"type": "string", "description": "Tekst do wpisania, maksymalnie 5000 znaków"}}, "required": ["selector", "text"]},
        },
    },
]


def tools_for_agent(*, build_mode: bool, run_mode: bool, helper_mode: bool = False) -> list[dict[str, Any]]:
    """Return only tools allowed by the explicit UI mode for this request."""
    if helper_mode:
        return []
    read_only = {
        "list_project_files", "read_project_file", "search_project_text",
        "read_attached_file", "ask_helper_agent", "capture_preview_screenshot",
        "inspect_preview", "preview_click", "preview_type",
    }
    write_tools = {"write_project_file", "write_project_files"}
    if build_mode:
        read_only.update(write_tools)
    if run_mode:
        read_only.add("run_project_command")
    return [
        schema for schema in TOOL_SCHEMAS
        if (schema.get("function") or {}).get("name") in read_only
    ]
