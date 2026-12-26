from __future__ import annotations

import json
import shutil
import time
from pathlib import Path
from threading import Event
from typing import Any

from PySide6.QtCore import QThread, Signal

from app.agent.ollama_client import OllamaClient, tools_for_agent
from app.core.project import ProjectManager, SENSITIVE_NAMES, SENSITIVE_SUFFIXES, is_supported_text_file
from app.core.file_changes import save_text_with_backup
from app.core.attachments import read_selected_attachment, read_project_file_content
from app.core.runner import ProcessRunner
from app.core.resources import unload_ollama_models
from app.core.preview_actions import build_click_script, build_type_script
from app.core.agent_prompt import build_agent_system_prompt, should_nudge_to_implement, compact_history_messages, meaningful_project_files
from app.core.task_continuation import (
    compact_messages_for_continuation,
    describe_agent_action,
    is_context_overflow_error,
)


class PreviewActionRequest:
    """Request executed on the GUI thread; the agent worker waits for its result."""

    def __init__(self, action: str, args: dict[str, Any]) -> None:
        self.action = action
        self.args = args
        self.event = Event()
        self.result = "Nie wykonano akcji podglądu."

    def resolve(self, result: str) -> None:
        self.result = str(result)
        self.event.set()


class ApprovalRequest:
    def __init__(
        self, title: str, details: str, *, kind: str = "generic",
        path: str = "", reason: str = "", old_content: str = "", new_content: str = "",
        files: list[dict[str, str]] | None = None,
    ) -> None:
        self.title = title
        self.details = details
        self.kind = kind
        self.path = path
        self.reason = reason
        self.old_content = old_content
        self.new_content = new_content
        self.files = files or []
        self.event = Event()
        self.approved = False

    def resolve(self, approved: bool) -> None:
        self.approved = approved
        self.event.set()


class AgentWorker(QThread):
    token = Signal(str)
    status = Signal(str)
    approval_requested = Signal(object)
    completed = Signal(str, str)  # final response, task id
    failed = Signal(str)
    tool_event = Signal(str)
    file_changed = Signal(str)
    usage = Signal(int, int, str)  # prompt tokens, generated tokens, model
    context_usage = Signal(int, int, str)  # prompt tokens, request context limit, model
    preview_action_requested = Signal(object)

    def __init__(
        self,
        client: OllamaClient,
        project: ProjectManager,
        runner: ProcessRunner,
        model: str,
        helper_model: str,
        helper_mode: bool,
        user_text: str,
        history: list[dict[str, str]],
        attachments: list[tuple[str, str]],
        allow_run: bool,
        num_ctx: int,
        keep_alive: str,
        allow_preview_control: bool = False,
        build_mode: bool = False,
        run_mode: bool = False,
    ) -> None:
        super().__init__()
        self.client = client
        self.project = project
        self.runner = runner
        self.model = model
        self.helper_model = helper_model
        self.helper_mode = helper_mode
        self.user_text = user_text
        self._effective_task_goal = user_text
        # A dozen 8K-character turns can exceed the entire context of an 8K-token model.
        # Preserve only recent, compact conversation context; project memory/files are queried separately.
        self.history = compact_history_messages(history, max_messages=8, max_total_chars=6500, max_message_chars=1800)
        self.attachments = attachments
        self.allow_run = allow_run
        self.num_ctx = num_ctx
        self.keep_alive = keep_alive
        self.allow_preview_control = allow_preview_control
        self.build_mode = bool(build_mode and not helper_mode)
        self.run_mode = bool(run_mode and not helper_mode)
        self._preview_screenshot_count = 0
        self._cancel = Event()
        self.task_id = time.strftime("%Y%m%d_%H%M%S") + f"_{time.time_ns() % 1_000_000:06d}"
        self.action_notes: list[str] = []
        self.files_written_paths: list[str] = []
        self.files_read_paths: list[str] = []
        self.read_file_summaries: dict[str, str] = {}
        self._last_prompt_tokens = 0
        self._context_compactions = 0
        self._length_continuations = 0
        self._previous_checkpoint: dict[str, Any] = {}

    def _save_task_checkpoint(self, status: str, next_step: str = "") -> None:
        """Persist enough state to resume an interrupted implementation from Koduj."""
        if not self.project.memory_dir:
            return
        target = self.project.memory_dir / "ACTIVE_TASK.json"
        payload = {
            "task_id": self.task_id,
            "status": status,
            "goal": self._effective_task_goal,
            "model": self.model,
            "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "actions": self.action_notes[-60:],
            "files_written": self.files_written_paths[-80:],
            "files_read": self.files_read_paths[-80:],
            "read_file_summaries": {key: value[:1400] for key, value in list(self.read_file_summaries.items())[-10:]},
            "next_step": next_step,
            "context_compactions": self._context_compactions,
        }
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            temporary = target.with_suffix(".json.tmp")
            temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            temporary.replace(target)
        except OSError as exc:
            self.tool_event.emit(f"Nie udało się zapisać checkpointu zadania: {exc}")

    def _record_usage(self, usage: dict[str, int], model: str, context_limit: int) -> None:
        prompt_tokens = int(usage.get("prompt_tokens", 0))
        completion_tokens = int(usage.get("completion_tokens", 0))
        self._last_prompt_tokens = prompt_tokens
        self.usage.emit(prompt_tokens, completion_tokens, model)
        self.context_usage.emit(prompt_tokens, context_limit, model)

    def _record_action(self, name: str, args: dict[str, Any], result: str) -> None:
        what, next_step = describe_agent_action(name, args, result)
        note = f"CO ZROBIŁEM: {what}\nNASTĘPNY ETAP: {next_step}"
        self.action_notes.append(note)
        result_lower = str(result).casefold()
        write_succeeded = (
            result_lower.startswith("zapisano")
            or result_lower.startswith("pakiet zapisany") and "częściowo" not in result_lower
        )
        if name == "read_project_file" and not result_lower.startswith(("odmowa", "nie znaleziono", "błąd", "nie udało")):
            read_path = str(args.get("path", "")).replace("\\", "/").strip()
            read_key = read_path.casefold()
            if read_path and not result.startswith("CHECKPOINT_REUSED_READ:"):
                if read_key not in {item.casefold() for item in self.files_read_paths}:
                    self.files_read_paths.append(read_path)
                self.read_file_summaries[read_key] = str(result)[:900]
        if name in {"write_project_file", "write_project_files"} and write_succeeded:
            if name == "write_project_file":
                path = str(args.get("path", "")).strip()
                if path and path not in self.files_written_paths:
                    self.files_written_paths.append(path)
            else:
                for item in args.get("files", []) if isinstance(args.get("files", []), list) else []:
                    path = str(item.get("path", "")).strip() if isinstance(item, dict) else ""
                    if path and path not in self.files_written_paths:
                        self.files_written_paths.append(path)
        self._save_task_checkpoint("active", next_step)
        self.tool_event.emit(note)

    def _compact_after_context_pressure(self, messages: list[dict[str, Any]], context_limit: int) -> list[dict[str, Any]]:
        self._context_compactions += 1
        compacted = compact_messages_for_continuation(
            messages,
            task_goal=self._effective_task_goal,
            action_notes=self.action_notes,
            files_written=self.files_written_paths,
            files_read=self.files_read_paths,
            read_summaries=self.read_file_summaries,
            continuation_number=self._context_compactions,
            # Each later compaction is smaller, so an overflow cannot keep sending
            # nearly the same oversized prompt back to Ollama.
            max_chars=max(
                6000,
                min(22000, int(context_limit * 1.8 * (0.84 ** max(0, self._context_compactions - 1)))),
            ),
        )
        self._save_task_checkpoint(
            "context_compacted",
            "Kontekst skrócony; kontynuować od następnego niewykonanego kroku na podstawie checkpointu.",
        )
        self.tool_event.emit(
            f"KONTEKST ZBLIŻYŁ SIĘ DO LIMITU: skompresowałem historię i zapisałem checkpoint "
            f"(etap kompresji {self._context_compactions}). Kontynuuję od ostatniego potwierdzonego działania."
        )
        return compacted

    def cancel(self) -> None:
        self._cancel.set()

    def _approve(
        self, title: str, details: str, *, kind: str = "generic",
        path: str = "", reason: str = "", old_content: str = "", new_content: str = "",
        files: list[dict[str, str]] | None = None,
    ) -> bool:
        request = ApprovalRequest(
            title, details, kind=kind, path=path, reason=reason,
            old_content=old_content, new_content=new_content, files=files,
        )
        self.approval_requested.emit(request)
        deadline = time.monotonic() + 300
        while not request.event.wait(timeout=0.25):
            if self._cancel.is_set() or time.monotonic() >= deadline:
                return False
        return request.approved

    def _request_preview_action(self, action: str, args: dict[str, Any]) -> str:
        request = PreviewActionRequest(action, args)
        self.preview_action_requested.emit(request)
        deadline = time.monotonic() + 30
        while not request.event.wait(timeout=0.2):
            if self._cancel.is_set():
                return "Akcja podglądu anulowana przez użytkownika."
            if time.monotonic() >= deadline:
                return "Przekroczono limit czasu oczekiwania na odpowiedź podglądu."
        return request.result

    def _execute_tool(self, name: str, args: dict[str, Any]) -> str:
        root = self.project.require_root()
        if name == "capture_preview_screenshot":
            if self._preview_screenshot_count >= 2:
                return "Limit dwóch zrzutów ekranu na jedno zadanie został osiągnięty."
            self._preview_screenshot_count += 1
            return self._request_preview_action("screenshot", {})
        if name == "inspect_preview":
            return self._request_preview_action("inspect", {})
        if name == "preview_click":
            if self.helper_mode or not self.allow_preview_control:
                return "Sterowanie podglądem jest wyłączone. Użytkownik musi włączyć opcję 'Zezwól agentowi klikać i wpisywać w podglądzie'."
            selector = str(args.get("selector", ""))
            try:
                build_click_script(selector)  # Validate the selector before requesting UI execution.
            except ValueError as exc:
                return f"Odmowa: {exc}"
            return self._request_preview_action("click", {"selector": selector})
        if name == "preview_type":
            if self.helper_mode or not self.allow_preview_control:
                return "Sterowanie podglądem jest wyłączone. Użytkownik musi włączyć opcję 'Zezwól agentowi klikać i wpisywać w podglądzie'."
            selector = str(args.get("selector", ""))
            value = str(args.get("text", ""))
            try:
                build_type_script(selector, value)  # Validate size and selector before requesting UI execution.
            except ValueError as exc:
                return f"Odmowa: {exc}"
            return self._request_preview_action("type", {"selector": selector, "text": value})
        if name == "read_attached_file":
            requested = str(args.get("path", "")).strip()
            start_line = max(1, int(args.get("start_line", 1) or 1))
            max_lines = max(1, min(300, int(args.get("max_lines", 180) or 180)))
            if not requested:
                return "Nie podano ścieżki załącznika."
            try:
                content = read_selected_attachment(
                    requested, self.attachments, start_line=start_line, max_lines=max_lines, max_chars=24_000
                )
            except Exception as exc:
                return f"Nie udało się odczytać wybranego załącznika: {exc}"
            self.tool_event.emit(f"Odczytano fragment jawnie dołączonego pliku spoza projektu: {Path(requested).name}")
            return content
        if name == "list_project_files":
            items = self.project.list_files(str(args.get("subpath", "")), max_items=250)
            return "Pliki projektu (maks. 250):\n" + ("\n".join(items) if items else "Brak plików.")
        if name == "read_project_file":
            rel = str(args.get("path", "")).strip()
            path = self.project.safe_path(rel)
            if not path.is_file():
                return f"Nie znaleziono pliku: {rel}"
            if path.name.lower() in SENSITIVE_NAMES or path.suffix.lower() in SENSITIVE_SUFFIXES:
                return "Odmowa odczytu: plik wygląda na plik z sekretami/kluczami. Dołącz go ręcznie, jeśli świadomie chcesz udostępnić jego treść agentowi."
            normalized_rel = rel.replace("\\", "/").strip()
            normalized_key = normalized_rel.casefold()
            read_keys = {item.casefold() for item in self.files_read_paths}
            written_keys = {item.casefold() for item in self.files_written_paths}
            is_workshop_doc = normalized_key in {
                ".agent/product_brief.md", ".agent/technical_blueprint.md", ".agent/mvp_roadmap.md"
            }
            if is_workshop_doc and normalized_key in read_keys and normalized_key not in written_keys:
                previous = self.read_file_summaries.get(normalized_key, "")
                return (
                    "CHECKPOINT_REUSED_READ: ten dokument został już odczytany w bieżącym zadaniu. "
                    "Nie ponawiaj odczytu. Wykorzystaj zapamiętany fragment i przejdź do istniejącego kodu oraz następnego niewykonanego kroku roadmapy.\n"
                    + previous[:1400]
                )
            content = read_project_file_content(path, max_chars=48_000)
            if content.startswith(("Nie znaleziono", "Odmowa", "Błąd", "Nieobsługiwany", "Plik przekracza", "Nie udało się")):
                return content
            body = content.split("\n\n", 1)[1] if "\n\n" in content else content
            lines = body.splitlines()
            start_line = max(1, int(args.get("start_line", 1) or 1))
            max_lines = max(1, min(600, int(args.get("max_lines", 300) or 300)))
            selected = lines[start_line - 1:start_line - 1 + max_lines]
            numbered = "\n".join(f"{start_line + index:>5}: {line}" for index, line in enumerate(selected))
            return f"PLIK: {rel}\nLINIE / FRAGMENT: {start_line}–{start_line + len(selected) - 1} z {len(lines)}\n{numbered}"
        if name == "search_project_text":
            results = self.project.search_text(str(args.get("query", "")), max_results=40)
            return "Wyniki wyszukiwania:\n" + ("\n".join(results) if results else "Brak wyników.")
        if name == "write_project_file":
            if not self.build_mode:
                return "Odmowa zapisu: to zadanie jest w trybie rozmowy. Poczekaj na wyraźne polecenie kodowania."
            rel = str(args.get("path", ""))
            content = str(args.get("content", ""))
            reason = str(args.get("reason", "Brak uzasadnienia"))
            if not rel or len(content) > 1_500_000:
                return "Odmowa: nieprawidłowa ścieżka lub plik przekracza limit 1,5 MB."
            target = self.project.safe_path(rel)
            if target == root or target.is_dir() or target.is_symlink():
                return "Odmowa: ścieżka nie wskazuje na zwykły plik."
            if target.name.lower() in SENSITIVE_NAMES or target.suffix.lower() in SENSITIVE_SUFFIXES:
                return "Odmowa zapisu: plik wygląda na plik z sekretami lub kluczami."
            if not is_supported_text_file(target):
                return "Odmowa zapisu: obsługiwane są tylko pliki tekstowe."
            if target.exists() and target.stat().st_size > 1_500_000:
                return "Odmowa: obecny plik przekracza limit kopii bezpieczeństwa 1,5 MB."
            self.tool_event.emit(f"Agent edytuje plik: {rel}")
            backup_relative = save_text_with_backup(self.project, rel, content)
            backup_note = f" Kopia poprzedniej wersji: `{backup_relative}`." if backup_relative else " Utworzono nowy plik."
            self.project.append_changelog(f"Agent zmienił `{rel}`. Powód: {reason}.{backup_note}")
            self.project.update_state(last_task=f"Zmiana pliku {rel}", last_file=rel)
            self.tool_event.emit(f"Zapisano plik: {rel}")
            self.file_changed.emit(rel)
            return f"Zapisano {rel}. Zmiana została odnotowana w .agent/CHANGELOG.md."
        if name == "write_project_files":
            if not self.build_mode:
                return "Odmowa zapisu: to zadanie jest w trybie rozmowy. Poczekaj na wyraźne polecenie kodowania."
            raw_files = args.get("files")
            reason = str(args.get("reason", "Przygotowanie zestawu plików projektu"))[:1000]
            if not isinstance(raw_files, list) or not raw_files or len(raw_files) > 12:
                return "Odmowa: pakiet musi zawierać od 1 do 12 plików."
            previews: list[dict[str, str]] = []
            seen: set[str] = set()
            total_chars = 0
            for item in raw_files:
                if not isinstance(item, dict):
                    return "Odmowa: nieprawidłowy wpis pliku w pakiecie."
                rel = str(item.get("path", "")).strip().replace("\\", "/")
                content = item.get("content")
                if not rel or not isinstance(content, str):
                    return "Odmowa: każdy plik musi zawierać ścieżkę i tekstową treść."
                normalized = str(Path(rel)).casefold()
                if normalized in seen:
                    return f"Odmowa: ścieżka {rel} występuje w pakiecie więcej niż raz."
                seen.add(normalized)
                if len(content) > 1_000_000:
                    return f"Odmowa: plik {rel} przekracza limit 1 MB."
                total_chars += len(content)
                if total_chars > 3_000_000:
                    return "Odmowa: łączna treść pakietu przekracza 3 MB. Podziel pracę na mniejsze zestawy."
                target = self.project.safe_path(rel)
                if target == root or target.is_dir() or target.is_symlink():
                    return f"Odmowa: ścieżka {rel} nie jest bezpiecznym plikiem."
                if target.name.lower() in SENSITIVE_NAMES or target.suffix.lower() in SENSITIVE_SUFFIXES:
                    return f"Odmowa zapisu: {rel} wygląda na plik z sekretami lub kluczami."
                if not is_supported_text_file(target):
                    return f"Odmowa zapisu: {rel} nie wygląda na obsługiwany plik tekstowy."
                if target.exists() and target.stat().st_size > 1_000_000:
                    return f"Odmowa: istniejący plik {rel} przekracza limit 1 MB."
                previews.append({"path": rel, "new_content": content})
            self.tool_event.emit(
                f"Agent rozpoczyna edycję {len(previews)} plików (łącznie {total_chars:,} znaków). Powód: {reason}"
            )
            written: list[str] = []
            backups: list[str] = []
            try:
                for item in previews:
                    target = self.project.safe_path(item["path"])
                    self.tool_event.emit(f"Agent edytuje plik: {item['path']}")
                    backup_relative = save_text_with_backup(self.project, item["path"], item["new_content"])
                    if backup_relative:
                        backups.append(backup_relative)
                    written.append(item["path"])
                    self.file_changed.emit(item["path"])
                    self.tool_event.emit(f"Zapisano plik: {item['path']}")
            except Exception as exc:
                return (
                    f"Pakiet zapisany częściowo ({len(written)}/{len(previews)} plików). Błąd: {exc}. "
                    f"Kopie istniejących plików: {', '.join(backups) or 'brak'}."
                )
            self.project.append_changelog(
                f"Agent utworzył/zaktualizował {len(written)} plików w jednym pakiecie. Powód: {reason}."
            )
            self.project.update_state(last_task=f"Pakiet zmian: {len(written)} plików", last_files=written)
            return "Zapisano pakiet plików:\n" + "\n".join(written)
        if name == "ask_helper_agent":
            if self.helper_mode:
                return "Agent pomocniczy nie może uruchamiać kolejnego pomocnika."
            question = str(args.get("question", "")).strip()
            if not question:
                return "Nie podano pytania dla pomocnika."
            self.status.emit(f"Przekazuję zadanie pomocnikowi: {self.helper_model}")
            self.tool_event.emit(f"Przełączenie na agenta pomocniczego: {self.helper_model}")
            # Unload the main model before loading the helper to avoid keeping both in VRAM.
            unload_ollama_models(self.client.base_url)
            helper_messages = [
                {"role": "system", "content": "Jesteś pomocniczym, lokalnym rozmówcą programistycznym. Działasz wyłącznie do odczytu. Prowadzisz ciągłą rozmowę, uwzględniaj wcześniejsze wiadomości i pamięć projektu. Odpowiadaj po polsku, analizuj krytycznie i podawaj konkretne wnioski. Nie zmieniaj plików i nie uruchamiaj poleceń.\n\nPamięć projektu:\n" + self.project.memory_context()},
            ]
            for item in self.history[-12:]:
                if item.get("role") in {"user", "assistant"}:
                    helper_messages.append({"role": item["role"], "content": item.get("content", "")[:8000]})
            helper_messages.append({"role": "user", "content": question})
            helper_think, helper_think_note = self.client.thinking_setting(self.helper_model)
            self.tool_event.emit(f"Thinking pomocnika {self.helper_model}: {helper_think_note}")
            helper_ctx = min(self.num_ctx, 4096)
            response = self.client.chat(
                model=self.helper_model,
                messages=helper_messages,
                tools=None,
                keep_alive=0,
                num_ctx=helper_ctx,
                think=helper_think,
                cancel_check=self._cancel.is_set,
                on_usage=lambda usage: (
                    self.usage.emit(int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0)), self.helper_model),
                    self.context_usage.emit(int(usage.get("prompt_tokens", 0)), helper_ctx, self.helper_model),
                ),
            )
            return "WYNIK AGENTA POMOCNICZEGO (" + self.helper_model + "):\n" + (response.get("content", "").strip() or "Brak odpowiedzi.")
        if name == "run_project_command":
            if not self.allow_run or not self.run_mode:
                return "Odmowa: uruchamianie nie zostało wyraźnie polecone w tej wiadomości. Najpierw poproś użytkownika o osobne polecenie uruchomienia."
            command = str(args.get("command", ""))
            reason = str(args.get("reason", "Brak uzasadnienia"))
            if not command.strip() or len(command) > 1000:
                return "Odmowa: puste lub zbyt długie polecenie."
            approved = self._approve("Agent chce uruchomić polecenie", f"Katalog: {root}\nPolecenie: {command}\nPowód: {reason}\n\nPolecenie będzie uruchomione z uprawnieniami bieżącego użytkownika Windows. Czy zezwolić?")
            if not approved:
                return "Użytkownik nie zezwolił na uruchomienie polecenia."
            output: list[str] = []
            try:
                code = self.runner.run_command_text(command, root, lambda line: output.append(line), timeout=180)
                result = "\n".join(output[-100:])
                self.tool_event.emit(f"Zakończono polecenie (kod {code}): {command}")
                return f"Kod zakończenia: {code}\nWyjście:\n{result[-12000:] or '(brak wyjścia)'}"
            except Exception as exc:
                return f"Błąd uruchamiania: {exc}"
        return f"Nieznane narzędzie: {name}"

    def run(self) -> None:
        try:
            root = self.project.require_root()
            checkpoint_path = self.project.memory_dir / "ACTIVE_TASK.json" if self.project.memory_dir else None
            if checkpoint_path and checkpoint_path.is_file():
                try:
                    loaded = json.loads(checkpoint_path.read_text(encoding="utf-8"))
                    if isinstance(loaded, dict):
                        self._previous_checkpoint = loaded
                except (OSError, ValueError, TypeError):
                    self._previous_checkpoint = {}
            # When Koduj is clicked without text, continue the same task rather than
            # replacing its goal/action ledger with the continuation instruction.
            continuing = self.user_text.strip().upper().startswith("KONTYNUUJ")
            previous = self._previous_checkpoint
            if continuing and previous and str(previous.get("status", "")).casefold() in {
                "active", "paused", "interrupted", "context_compacted"
            }:
                previous_goal = str(previous.get("goal", "")).strip()
                if previous_goal:
                    self._effective_task_goal = previous_goal
                previous_task_id = str(previous.get("task_id", "")).strip()
                if previous_task_id:
                    self.task_id = previous_task_id
                self.action_notes = [str(item) for item in previous.get("actions", [])][-60:]
                self.files_written_paths = [str(item) for item in previous.get("files_written", [])][-80:]
                self.files_read_paths = [str(item) for item in previous.get("files_read", [])][-80:]
                saved_summaries = previous.get("read_file_summaries", {})
                self.read_file_summaries = {
                    str(key): str(value)[:1400] for key, value in saved_summaries.items()
                } if isinstance(saved_summaries, dict) else {}
                self._context_compactions = int(previous.get("context_compactions", 0) or 0)
                self.status.emit("Przywrócono checkpoint: cel, działania, odczytane pliki i zapisy. Kontynuuję od następnego kroku…")
            self._save_task_checkpoint("active", "Rozpoznanie projektu i przygotowanie następnego działania.")
            self.status.emit("Sprawdzam połączenie z lokalnym Ollama…")
            installed_models = self.client.list_models()
            if self.model not in installed_models:
                names = ", ".join(installed_models[:20]) or "brak pobranych modeli"
                raise RuntimeError(
                    f"Model {self.model} nie jest zainstalowany w Ollama. Dostępne modele: {names}. "
                    f"Pobierz go poleceniem: ollama pull {self.model}"
                )
            self.status.emit(f"Połączono z Ollama. Model {self.model} jest dostępny. Przygotowuję kontekst projektu…")
            model_think, thinking_note = self.client.thinking_setting(self.model)
            self.status.emit(f"Thinking · {self.model}: {thinking_note}")
            request_ctx_limit = min(self.num_ctx, 4096) if self.helper_mode else self.num_ctx
            listed_files = meaningful_project_files(self.project.list_files(max_items=200))
            project_files: list[str] = []
            file_chars = 0
            for relative in listed_files:
                if file_chars + len(relative) + 1 > 4200:
                    project_files.append("…[lista plików skrócona; użyj list_project_files dla konkretnego katalogu]…")
                    break
                project_files.append(relative)
                file_chars += len(relative) + 1
            memory_context = self.project.memory_context(max_chars=5600)
            checkpoint = self._previous_checkpoint
            if checkpoint and self.user_text.strip().upper().startswith("KONTYNUUJ"):
                try:
                    checkpoint_actions = checkpoint.get("actions", [])
                    checkpoint_files = checkpoint.get("files_written", [])
                    if checkpoint.get("status") in {
                        "active", "paused", "interrupted", "context_compacted"
                    }:
                        memory_context += (
                            "\n\nCHECKPOINT POPRZEDNIEGO ZADANIA DO KONTYNUACJI:\n"
                            f"Cel: {str(checkpoint.get('goal', ''))[:1800]}\n"
                            f"Potwierdzone działania: {json.dumps(checkpoint_actions[-20:], ensure_ascii=False)[:5000]}\n"
                            f"Pliki zapisane: {', '.join(str(item) for item in checkpoint_files[-40:])}\n"
                            f"Pliki już odczytane (nie powtarzaj): {', '.join(str(item) for item in checkpoint.get('files_read', [])[-40:])}\n"
                            f"Fragmenty odczytu: {json.dumps(checkpoint.get('read_file_summaries', {}), ensure_ascii=False)[:5000]}\n"
                            f"Następny etap: {str(checkpoint.get('next_step', ''))[:700]}"
                        )
                except (OSError, ValueError, TypeError):
                    pass
            system = build_agent_system_prompt(
                root, project_files, memory_context,
                helper_mode=self.helper_mode, build_mode=self.build_mode, run_mode=self.run_mode,
            )
            messages: list[dict[str, Any]] = [{"role": "system", "content": system}]
            if self.helper_mode:
                # Manual helper requests also unload a previously resident main model.
                unload_ollama_models(self.client.base_url)
            for item in self.history:
                if item.get("role") in {"user", "assistant"}:
                    messages.append({"role": item["role"], "content": item.get("content", "")[:8000]})
            user_content = self.user_text
            image_blobs: list[str] = []
            attachment_chars = 0
            max_attachment_chars = 14000
            for filename, content in self.attachments:
                if content.startswith("__IMAGE_BASE64__:"):
                    if len(image_blobs) < 2:
                        image_blobs.append(content.split(":", 1)[1])
                        user_content += f"\n\n--- ZAŁĄCZONY OBRAZ: {Path(filename).name} ---\nPrzeanalizuj ten obraz jako załącznik."
                    else:
                        user_content += f"\n\n[Pominięto dodatkowy obraz {Path(filename).name}: limit dwóch obrazów na zapytanie.]"
                    continue
                remaining = max_attachment_chars - attachment_chars
                if remaining <= 0:
                    user_content += "\n\n[Pozostałe załączniki tekstowe pominięto z powodu limitu kontekstu. Dołącz je osobno lub umieść w projekcie.]"
                    break
                snippet = content[:min(7000, remaining)]
                attachment_chars += len(snippet)
                if len(snippet) < len(content):
                    snippet += "\n[Załącznik skrócony z powodu limitu kontekstu.]"
                user_content += f"\n\n--- ZAŁĄCZONY PLIK: {Path(filename).name} ---\n{snippet}"
            user_message: dict[str, Any] = {"role": "user", "content": user_content}
            if image_blobs:
                user_message["images"] = image_blobs
            messages.append(user_message)
            # Preserve the original user goal when this run resumes a checkpoint.
            # The continuation instruction is only a transport command, not a new task.
            if not (continuing and self._effective_task_goal.strip()):
                self._effective_task_goal = user_content
            self._save_task_checkpoint("active", "Kontekst zadania i załączniki przygotowane; rozpoczynam pracę.")
            final_text = ""
            # More tool steps are allowed; repetition protection and user approval still apply.
            max_tool_rounds = 24
            implementation_nudge_count = 0
            prior_user_context = "\n".join(
                str(item.get("content", "")) for item in self.history[-6:] if item.get("role") == "user"
            )
            build_intent = should_nudge_to_implement(self.user_text, self.build_mode)
            tool_call_counts: dict[str, int] = {}
            files_written = bool(self.files_written_paths)
            task_paused = False
            for round_index in range(max_tool_rounds + 1):
                if self._cancel.is_set():
                    raise RuntimeError("Anulowano przez użytkownika.")
                self.status.emit(f"Odpowiedź modelu: {self.model} · krok {round_index + 1}")
                try:
                    response = self.client.chat(
                        model=self.model,
                        messages=messages,
                        tools=tools_for_agent(build_mode=self.build_mode, run_mode=self.run_mode, helper_mode=self.helper_mode) or None,
                        keep_alive="0" if self.helper_mode else self.keep_alive,
                        num_ctx=request_ctx_limit,
                        think=model_think,
                        on_token=self.token.emit,
                        cancel_check=self._cancel.is_set,
                        on_usage=lambda usage, current_model=self.model, ctx=request_ctx_limit: self._record_usage(
                            usage, current_model, ctx
                        ),
                    )
                except Exception as exc:
                    if is_context_overflow_error(exc):
                        if self._context_compactions < 10:
                            self.status.emit("Kontekst osiągnął limit. Zachowuję postęp, mocniej skracam historię i kontynuuję…")
                            messages = self._compact_after_context_pressure(messages, request_ctx_limit)
                            continue
                        final_text = (
                            "Kontekst nadal przekracza limit po wielokrotnej kompresji. "
                            "Zachowałem cel, listę wykonanych działań i checkpoint w `.agent/ACTIVE_TASK.json`. "
                            "Nie zaczynaj od nowa: kliknij Koduj bez tekstu, aby wznowić od kolejnego niewykonanego kroku."
                        )
                        task_paused = True
                        self._save_task_checkpoint("paused", "Ponowić po checkpointcie; kontekst został wielokrotnie skompresowany.")
                        self.tool_event.emit("Praca wstrzymana ochronnie po 10 kompresjach; checkpoint jest gotowy do wznowienia przyciskiem Koduj.")
                        break
                    raise
                calls = response.get("tool_calls") or []
                if not calls:
                    final_text = response.get("content", "").strip()
                    if response.get("done_reason") == "length":
                        if self._length_continuations < 3 and final_text:
                            self._length_continuations += 1
                            self.status.emit(
                                f"Model uciął odpowiedź na granicy generowania. Kontynuuję brakujący fragment "
                                f"({self._length_continuations}/3), zachowując dotychczasowy wynik…"
                            )
                            messages.append({"role": "assistant", "content": final_text})
                            messages.append({
                                "role": "user",
                                "content": (
                                    "Poprzednia odpowiedź została ucięta przez limit generowania modelu. "
                                    "Kontynuuj dokładnie od miejsca przerwania. Nie powtarzaj wcześniejszych akapitów, "
                                    "zachowaj dotychczasowe decyzje i dokończ bieżący etap. Jeśli zadanie wymaga "
                                    "narzędzia, użyj go; jeśli już zakończyłeś etap, krótko podsumuj wynik i kolejny krok."
                                ),
                            })
                            self._save_task_checkpoint("active", "Dokończyć uciętą odpowiedź i kontynuować od bieżącego etapu.")
                            continue
                        self.tool_event.emit(
                            "Odpowiedź modelu osiągnęła limit generowania. Zachowałem dotychczasowy fragment; "
                            "jeśli pozostała praca, użyj Koduj ponownie, aby kontynuować z checkpointu."
                        )
                        task_paused = True
                    if build_intent and not files_written and implementation_nudge_count < 3 and round_index < max_tool_rounds:
                        implementation_nudge_count += 1
                        self.status.emit(
                            f"Model zakończył na opisie. Przypominam o wykonaniu implementacji ({implementation_nudge_count}/3)…"
                        )
                        messages.append({key: response[key] for key in ("role", "content", "tool_calls", "thinking") if key in response})
                        messages.append({
                            "role": "user",
                            "content": (
                                "Wciąż jesteś w TRYBIE IMPLEMENTACJI. Nie kończ zadania opisem ani samym odczytem dokumentacji. "
                                "Dokumenty warsztatu i pliki wymienione w checkpoint zostały już odczytane; nie odczytuj ponownie "
                                "PRODUCT_BRIEF.md, TECHNICAL_BLUEPRINT.md ani MVP_ROADMAP.md. Porównaj stan istniejących plików "
                                "z pierwszym niewykonanym zadaniem w MVP_ROADMAP. Wybierz jeden konkretny element i wykonaj go teraz: "
                                "utwórz lub zmodyfikuj potrzebne pliki przez write_project_files albo write_project_file. "
                                "Jeśli brakuje informacji, użyj wyszukiwania lub odczytaj konkretny plik źródłowy, nie powtarzaj dokumentacji. "
                                "Jeśli narzędzie zapisu zwróci błąd, popraw rzeczywistą przyczynę i ponów tylko tę operację. "
                                "Jeżeli istnieje twardy bloker uniemożliwiający zapis, opisz go precyzyjnie i zapisz checkpoint jako wstrzymany."
                            ),
                        })
                        continue
                    break
                messages.append({key: response[key] for key in ("role", "content", "tool_calls", "thinking") if key in response})
                preview_images: list[str] = []
                for call in calls:
                    function = call.get("function") or {}
                    name = function.get("name", "")
                    args = function.get("arguments") or {}
                    if isinstance(args, str):
                        try:
                            args = json.loads(args)
                        except json.JSONDecodeError:
                            args = {}
                    signature = name + "|" + json.dumps(args, ensure_ascii=False, sort_keys=True, default=str)
                    tool_call_counts[signature] = tool_call_counts.get(signature, 0) + 1
                    if tool_call_counts[signature] > 2:
                        result = "Przerwano powtarzające się identyczne wywołanie narzędzia. Przejdź do następnego kroku lub przygotuj odpowiedź końcową."
                        messages.append({"role": "tool", "tool_name": name, "content": result})
                        self.tool_event.emit(f"Zabezpieczenie: przerwano powtarzane wywołanie {name}.")
                        self._record_action(name, args if isinstance(args, dict) else {}, result)
                        continue
                    self.status.emit(f"Agent używa narzędzia: {name}")
                    self.tool_event.emit(f"Wywołano narzędzie: {name}")
                    try:
                        result = self._execute_tool(name, args if isinstance(args, dict) else {})
                    except Exception as exc:
                        result = f"Narzędzie zgłosiło błąd: {exc}"
                    # Show a compact outcome for every tool, not only the invocation.
                    # File contents stay in the model context; the visible log records what was read/found.
                    if name == "list_project_files":
                        outcome = f"Lista plików zwrócona ({max(0, len(str(result).splitlines()) - 1)} pozycji)."
                    elif name == "read_project_file":
                        outcome = f"Odczytano plik ({len(str(result)):,} znaków)." if not str(result).startswith(("Odmowa", "Nie znaleziono", "Błąd")) else str(result)[:220]
                    elif name == "search_project_text":
                        outcome = f"Wyszukiwanie zakończone; wyników/wierszy: {max(0, len(str(result).splitlines()) - 1)}."
                    elif name in {"write_project_file", "write_project_files"}:
                        outcome = str(result).replace("\n", " · ")[:260]
                    else:
                        outcome = str(result).replace("\n", " · ")[:220]
                    self.tool_event.emit(f"Wynik {name}: {outcome}")
                    self._record_action(name, args if isinstance(args, dict) else {}, str(result))
                    result_lower = str(result).casefold()
                    if name in {"write_project_file", "write_project_files"} and (
                        result_lower.startswith("zapisano")
                        or result_lower.startswith("pakiet zapisany") and "częściowo" not in result_lower
                    ):
                        files_written = True
                    if name == "capture_preview_screenshot" and isinstance(result, str) and result.startswith("PREVIEW_SCREENSHOT_B64:"):
                        image_data = result.split(":", 1)[1]
                        messages.append({"role": "tool", "tool_name": name, "content": "Zrzut ekranu został wykonany. Obraz jest dołączony w kolejnym komunikacie użytkownika."})
                        preview_images.append(image_data)
                    else:
                        messages.append({"role": "tool", "tool_name": name, "content": str(result)[:16000]})
                for image_data in preview_images:
                    messages.append({"role": "user", "content": "Oto aktualny zrzut ekranu podglądu. Przeanalizuj wizualnie jego zawartość.", "images": [image_data]})
                # Proactively compact before the next request, instead of waiting for Ollama
                # to reject an overfull prompt. Tool results have already been checkpointed.
                context_threshold = max(1200, int(request_ctx_limit * 0.75))
                if (
                    self._last_prompt_tokens >= context_threshold
                    and self._context_compactions < 10
                    and round_index < max_tool_rounds
                ):
                    self.status.emit("Wykorzystanie kontekstu jest wysokie. Zachowuję wykonane działania i kontynuuję na skróconym kontekście…")
                    messages = self._compact_after_context_pressure(messages, request_ctx_limit)
                if round_index == max_tool_rounds:
                    final_text = (
                        "Osiągnięto limit 24 kolejnych kroków narzędziowych. Postęp został zapisany w "
                        "`.agent/ACTIVE_TASK.json`. Kliknij Koduj bez wpisywania tekstu, aby kontynuować od checkpointu."
                    )
                    task_paused = True
                    self._save_task_checkpoint("paused", "Kontynuować od checkpointu po 24 krokach narzędziowych.")
            if not final_text:
                final_text = (
                    "Model zakończył wywołania, ale nie zwrócił odpowiedzi tekstowej. "
                    "Sprawdź dziennik działań, wersję Ollama i model. Jeśli wykonał zapis plików, "
                    "odśwież drzewo projektu; w przeciwnym razie ponów zadanie z krótszym kontekstem."
                )
            if build_intent and not files_written:
                task_paused = True
                final_text += (
                    "\n\n**Zadanie nie jest zakończone:** w tej sesji nie zapisano żadnych plików projektu. "
                    "Nie traktuj opisu ani odczytu dokumentacji jako implementacji. Zapisano checkpoint. "
                    "Kliknij Koduj bez tekstu, aby ponowić od pierwszego niewykonanego etapu; agent ma wykorzystać zapisane odczyty "
                    "i nie czytać ponownie tych samych dokumentów."
                )
            task_id = self.task_id
            if self.project.memory_dir:
                self.project.update_state(last_task=self.user_text[:500])
                task_path = self.project.memory_dir / "tasks" / f"{task_id}.md"
                task_status = "paused" if task_paused else "completed"
                task_next_step = (
                    "Kontynuować od checkpointu po kliknięciu Koduj." if task_paused
                    else "Nie potrzebuję teraz decyzji. Bieżący zakres został zapisany. Możesz przejrzeć zmienione pliki; aby przejść do następnego niewykonanego etapu roadmapy, kliknij Koduj bez tekstu. Uruchomienie aplikacji lub testów wymaga osobnego polecenia i Twojego potwierdzenia."
                )
                actions_text = "\n".join(f"- {item}" for item in self.action_notes[-60:]) or "- Brak potwierdzonych działań narzędziowych."
                files_text = "\n".join(f"- `{item}`" for item in self.files_written_paths[-80:]) or "- Brak potwierdzonych zapisów."
                task_path.write_text(
                    f"# Zadanie {task_id}\n\n## Stan\n{task_status}\n\n"
                    f"## Pierwotne polecenie\n{self._effective_task_goal or self.user_text}\n\n"
                    f"## Potwierdzone działania\n{actions_text}\n\n"
                    f"## Zapisane pliki\n{files_text}\n\n"
                    f"## Następny etap\n{task_next_step}\n\n## Wynik ostatniego przebiegu\n{final_text}\n",
                    encoding="utf-8",
                )
            self._save_task_checkpoint(
                "paused" if task_paused else "completed",
                "Kontynuować od checkpointu po kliknięciu Koduj." if task_paused
                else "Nie potrzebuję teraz decyzji. Bieżący zakres został zapisany. Możesz przejrzeć zmienione pliki; aby przejść do następnego niewykonanego etapu roadmapy, kliknij Koduj bez tekstu. Uruchomienie aplikacji lub testów wymaga osobnego polecenia i Twojego potwierdzenia.",
            )
            self.completed.emit(final_text, task_id)
        except Exception as exc:
            self._save_task_checkpoint("interrupted", "Sprawdź checkpoint i kontynuuj po kliknięciu Koduj.")
            self.failed.emit(str(exc))
