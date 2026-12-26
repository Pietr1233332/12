from __future__ import annotations

import json
import time
from pathlib import Path
from threading import Event
from typing import Any

from PySide6.QtCore import QThread, Signal

from app.agent.ollama_client import OllamaClient
from app.core.brainstorm import (
    build_creative_researcher_prompt,
    build_feasibility_prototyper_prompt,
    build_helper_discussion_prompt,
    build_moderator_prompt,
    build_product_owner_decision_prompt,
    build_product_owner_kickoff_prompt,
    build_workshop_document_repair_prompt,
    extract_workshop_documents,
    validate_workshop_document,
    select_brainstorm_roles,
    resolve_brainstorm_models,
    save_workshop_documents,
    brainstorm_timeouts,
)
from app.core.project import ProjectManager


class BrainstormWorker(QThread):
    """Sequential local-agent roundtable; emits every participant turn for the chat UI."""

    status = Signal(str)
    activity = Signal(str)
    turn_completed = Signal(str, str, str)  # agent label, model, visible message
    usage = Signal(int, int, str)
    context_usage = Signal(int, int, str)
    models_resolved = Signal(list, str)  # selected participant models, moderator
    completed = Signal(str)  # task id
    failed = Signal(str)

    def __init__(
        self,
        client: OllamaClient,
        project: ProjectManager,
        idea: str,
        attachments: list[tuple[str, str]],
        main_model: str,
        helper_model: str,
        num_ctx: int = 8192,
        agent_count: int = 3,
        conversation_history: list[dict[str, str]] | None = None,
        participant_models: list[str] | None = None,
        moderator_model: str | None = None,
        request_timeout: int = 300,
        debate_rounds: int = 1,
        workflow_mode: str = "product_design",
    ) -> None:
        super().__init__()
        self.client = client
        self.project = project
        self.idea = idea
        self.attachments = attachments
        self.main_model = main_model
        self.helper_model = helper_model
        self.num_ctx = max(2048, min(int(num_ctx), 8192))
        self.workflow_mode = workflow_mode if workflow_mode in {"product_design", "helper_chat"} else "product_design"
        self.agent_count = 2 if self.workflow_mode == "helper_chat" else 3
        # Keep an empty list when no explicit choices are passed (inline helper mode).
        # The resolver then safely falls back to the main model if the helper is not installed.
        self.participant_models = list(participant_models or [])
        self.moderator_model = (moderator_model or main_model).strip()
        self.request_timeout = max(30, min(int(request_timeout), 360))
        self.debate_rounds = max(1, min(2, int(debate_rounds)))
        self.conversation_history = list(conversation_history or [])[-10:]
        self._cancel = Event()
        self.task_id = time.strftime("%Y%m%d_%H%M%S") + f"_{time.time_ns() % 1_000_000:06d}"
        self.turns: list[dict[str, str]] = []

    def cancel(self) -> None:
        self._cancel.set()

    def _attachment_payload(self) -> tuple[str, list[str]]:
        text_parts: list[str] = []
        images: list[str] = []
        remaining = 3500
        for filename, content in self.attachments:
            if content.startswith("__IMAGE_BASE64__:"):
                images.append(content.split(":", 1)[1])
                note = f"Załączony obraz: {Path(filename).name}. Uwzględnij go w analizie."
            else:
                header = f"Załączony plik: {Path(filename).name}\n"
                note = header + content[:max(0, remaining - len(header))]
            if len(note) > remaining:
                note = note[:remaining] + "\n[reszta załączników pominięta, aby zachować limit kontekstu]"
            text_parts.append(note)
            remaining -= len(note)
            if remaining <= 0:
                break
        return "\n\n".join(text_parts), images

    def _unload_after_failed_turn(self, model: str, label: str) -> None:
        """Best-effort unload after a timed-out/cancelled Ollama stream."""
        try:
            import requests
            requests.post(
                f"{self.client.base_url.rstrip('/')}/api/generate",
                json={"model": model, "prompt": "", "stream": False, "keep_alive": 0},
                timeout=(3, 8),
            ).raise_for_status()
            self.activity.emit(f"Po nieudanej rundzie rozładowano model {model}, aby zwolnić VRAM.")
        except Exception as exc:
            self.activity.emit(f"Nie udało się potwierdzić rozładowania {model}: {str(exc)[:180]}")

    def _call_model(
        self,
        label: str,
        model: str,
        user_content: str,
        images: list[str] | None = None,
        *,
        moderator: bool = False,
    ) -> str:
        if self._cancel.is_set():
            raise RuntimeError("Burza mózgów została anulowana przez użytkownika.")
        self.status.emit(f"{label} analizuje pomysł · {model}")
        default_timeout = min(self.request_timeout, 360)
        effective_timeout, idle_timeout = brainstorm_timeouts(
            model, moderator=moderator, default_timeout=default_timeout
        )
        self.activity.emit(
            f"Start wypowiedzi: {label} ({model}); długość odpowiedzi pozostawiona Ollama (bez limitu num_predict), "
            f"maks. {effective_timeout} s, bezczynność maks. {idle_timeout} s."
        )
        if self.workflow_mode == "product_design":
            system = (
                "Jesteś jednym z trzech wyspecjalizowanych agentów w ustrukturyzowanym warsztacie projektowania aplikacji. "
                "Wykonaj dokładnie etap przypisany w wiadomości użytkownika; nie przejmuj zadań innych ról. "
                "Twoja odpowiedź będzie pokazana w czacie pod nazwą roli. Nie ujawniaj ukrytego toku rozumowania — "
                "przedstawiaj wynik, decyzje, fakty, założenia i krótkie uzasadnienia. Nie wykonujesz narzędzi ani zmian w plikach. "
                "Odpowiadaj po polsku. Dostarcz wszystkie wymagane sekcje, nie skracaj odpowiedzi kosztem pominięcia punktów. "
                "Nie powtarzaj instrukcji ani treści poprzedników."
            )
        else:
            system = (
                "Jesteś lokalnym agentem pomocniczym w widocznej dla użytkownika rozmowie dwóch modeli. "
                "Odnieś się do wcześniejszej wypowiedzi drugiego modelu, dodaj własny punkt widzenia i konkretne wnioski. "
                "Nie ujawniaj ukrytego toku rozumowania. Nie wykonujesz narzędzi ani zmian w plikach. Odpowiadaj po polsku."
            )
        message: dict[str, Any] = {"role": "user", "content": user_content}
        if images:
            message["images"] = images
        think_value, think_note = self.client.thinking_setting(model)
        self.activity.emit(f"Thinking · {model}: {think_note}")
        response = self.client.chat(
            model=model,
            messages=[{"role": "system", "content": system}, message],
            tools=None,
            keep_alive=0,
            num_ctx=self.num_ctx,
            think=think_value,
            request_timeout=effective_timeout,
            read_timeout=idle_timeout,
            cancel_check=self._cancel.is_set,
            on_thinking_progress=lambda count, current_label=label, current_model=model: self.activity.emit(
                f"{current_label} ({current_model}) nadal analizuje — thinking wygenerował {count:,} znaków; treść rozumowania pozostaje ukryta."
            ),
            on_usage=lambda usage, current_model=model, ctx=self.num_ctx: (
                self.usage.emit(int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0)), current_model),
                self.context_usage.emit(int(usage.get("prompt_tokens", 0)), ctx, current_model),
            ),
        )
        answer = str(response.get("content", "")).strip()
        if not answer:
            raise RuntimeError(f"Agent {label} ({model}) nie zwrócił odpowiedzi.")
        self.turns.append({"agent": label, "model": model, "content": answer})
        self.turn_completed.emit(label, model, answer)
        self.activity.emit(f"Zakończono wypowiedź: {label}")
        return answer

    def _invoke_stage(
        self,
        label: str,
        model: str,
        prompt: str,
        previous_turns: list[tuple[str, str]],
        *,
        images: list[str] | None = None,
        moderator: bool = False,
    ) -> tuple[str, bool]:
        """Run one stage; keep the workshop moving after an individual model failure."""
        try:
            answer = self._call_model(label, model, prompt, images, moderator=moderator)
            previous_turns.append((label, answer[:5000]))
            return answer, True
        except Exception as model_error:
            if self._cancel.is_set():
                raise
            self._unload_after_failed_turn(model, label)
            message = (
                f"Nie udało się uzyskać odpowiedzi z modelu {model}. "
                f"Etap oznaczono jako nieukończony. Szczegóły: {str(model_error)[:500]}"
            )
            self.turns.append({"agent": label, "model": model, "content": message, "status": "failed"})
            self.turn_completed.emit(label, model, message)
            self.activity.emit(f"Etap {label} nie powiódł się; kontynuuję na podstawie dostępnych wyników.")
            previous_turns.append((label + " — błąd", message))
            return message, False

    def _build_project_context(self) -> tuple[str, list[str]]:
        self.activity.emit("Zbieram skrócony kontekst projektu: pamięć, strukturę i kluczowe pliki.")
        project_context = self.project.brainstorm_context(max_chars=7600)
        history_parts: list[str] = []
        history_budget = 2200
        for item in self.conversation_history:
            if history_budget <= 0:
                break
            role = item.get("agent") or item.get("role", "rozmówca")
            content = str(item.get("content", "")).strip()
            if content:
                excerpt = f"[{role}] {content[:min(600, history_budget)]}"
                history_parts.append(excerpt)
                history_budget -= len(excerpt)
        if history_parts:
            project_context += "\n\nOSTATNIA HISTORIA ROZMOWY (wybrane fragmenty):\n" + "\n\n".join(history_parts)
        attachment_text, images = self._attachment_payload()
        if attachment_text:
            project_context += "\n\nZAŁĄCZNIKI UŻYTKOWNIKA:\n" + attachment_text
        return project_context, images

    def _run_product_design_workshop(self, project_context: str, images: list[str]) -> tuple[str, str]:
        roles = select_brainstorm_roles(3)
        models = self.participant_models
        previous_turns: list[tuple[str, str]] = []
        successes = 0

        framing_prompt = build_product_owner_kickoff_prompt(self.idea[:8000], project_context)
        framing, ok = self._invoke_stage(
            roles[0].title + " · Problem + użytkownik + ograniczenia",
            models[0], framing_prompt, previous_turns, images=images,
        )
        successes += int(ok)

        exploration_prompt = build_creative_researcher_prompt(self.idea[:8000], project_context, framing)
        exploration, ok = self._invoke_stage(
            roles[1].title + " · generowanie możliwości",
            models[1], exploration_prompt, previous_turns,
        )
        successes += int(ok)

        feasibility_prompt = build_feasibility_prototyper_prompt(
            self.idea[:8000], project_context, framing, exploration
        )
        feasibility, ok = self._invoke_stage(
            roles[2].title + " · wykonalność i szkic MVP/API/UI",
            models[2], feasibility_prompt, previous_turns,
        )
        successes += int(ok)

        decision_prompt = build_product_owner_decision_prompt(self.idea[:8000], previous_turns)
        final_label = "Agent 1 — Moderator / Product Owner · Product Brief + Technical Blueprint + MVP Roadmap"
        summary, final_ok = self._invoke_stage(
            final_label,
            models[0],
            decision_prompt,
            previous_turns,
            moderator=True,
        )
        successes += int(final_ok)

        if successes == 0:
            raise RuntimeError("Żaden etap warsztatu nie zwrócił odpowiedzi. Sprawdź modele i logi Ollama.")
        if not final_ok:
            summary = (
                "# Product Brief — wersja robocza / niepełna\n\n"
                "> Agent 1 nie wygenerował końcowej decyzji. Poniżej zapisano wyniki dostępnych etapów; "
                "przed implementacją przejrzyj i uzupełnij wybór kierunku.\n\n"
                + "\n\n".join(f"## {name}\n{text}" for name, text in previous_turns)
            )
        feasibility_notes = feasibility if ok else ""
        extracted_documents = extract_workshop_documents(summary)
        document_overrides: dict[str, str] = {}
        repair_plan = (
            ("product_brief", models[0], "Agent 1 — uzupełnienie Product Brief", True),
            ("technical_blueprint", models[2], "Agent 3 — uzupełnienie Technical Blueprint", False),
            ("mvp_roadmap", models[0], "Agent 1 — rozpisanie MVP Roadmap", True),
        )
        incomplete_documents: list[str] = []
        for key, repair_model, repair_label, is_moderator in repair_plan:
            current = extracted_documents.get(key, "")
            issues = validate_workshop_document(key, current)
            if not issues:
                continue
            accepted = False
            # Permit two focused repair passes for a technical document. This keeps
            # quality control useful without allowing an unbounded repair loop.
            for repair_attempt in range(1, 3):
                self.activity.emit(
                    f"Kontrola jakości wykryła braki w {key} (próba {repair_attempt}/2): "
                    f"{', '.join(issues[:5])}."
                )
                repair_prompt = build_workshop_document_repair_prompt(
                    key, self.idea, current or "Brak poprawnego bloku dokumentu.", previous_turns, issues
                )
                repaired_answer, repair_ok = self._invoke_stage(
                    f"{repair_label} · poprawa {repair_attempt}/2", repair_model, repair_prompt,
                    previous_turns, moderator=is_moderator,
                )
                repaired_document = extract_workshop_documents(repaired_answer).get(key) if repair_ok else None
                if repaired_document:
                    current = repaired_document
                    extracted_documents[key] = repaired_document
                    issues = validate_workshop_document(key, current)
                    if not issues:
                        document_overrides[key] = current
                        accepted = True
                        self.activity.emit(f"Kontrola jakości: dokument {key} uzupełniony i zaakceptowany.")
                        break
                if not repaired_document and not repair_ok:
                    break
            if not accepted:
                incomplete_documents.append(key)
                self.activity.emit(
                    f"Dokument {key} nadal nie spełnia wymagań jakości. Zapiszę go jako wersję roboczą "
                    "z konkretną listą braków, zamiast oznaczać go jako kompletny."
                )

        documents = save_workshop_documents(
            self.project, self.idea, summary, feasibility_notes, document_overrides=document_overrides
        )
        # Validate what was actually persisted so a fallback cannot silently pass as complete.
        for key, relative in documents.items():
            filename = relative.rsplit("/", 1)[-1]
            persisted = (self.project.memory_dir / filename).read_text(encoding="utf-8", errors="replace")
            if validate_workshop_document(key, persisted) and key not in incomplete_documents:
                incomplete_documents.append(key)
        if incomplete_documents:
            self.activity.emit(
                "UWAGA: dokumenty wymagające ręcznego uzupełnienia: " + ", ".join(incomplete_documents)
                + ". Nie przekazuj ich jako kompletnej specyfikacji przed poprawą."
            )
        else:
            self.activity.emit("Kontrola jakości potwierdziła kompletność wszystkich trzech dokumentów warsztatu.")
        brief_relative = documents["product_brief"]
        self.activity.emit(
            "Zapisano trzy dokumenty warsztatu: "
            + ", ".join(documents.values())
            + ". Możesz przekazać kompletny plan agentowi; implementacja wymaga osobnego kliknięcia Koduj."
        )
        return summary, brief_relative

    def _run_helper_chat(self, project_context: str) -> tuple[str, str]:
        previous_turns: list[tuple[str, str]] = []
        successes = 0
        helper_roles = ["Agent główny", "Agent pomocniczy"]
        for index, label in enumerate(helper_roles):
            model = self.participant_models[index]
            prompt = build_helper_discussion_prompt(self.idea, label, project_context, previous_turns)
            _answer, ok = self._invoke_stage(label, model, prompt, previous_turns)
            successes += int(ok)
        if successes == 0:
            raise RuntimeError("Żaden z pomocniczych modeli nie zwrócił odpowiedzi.")
        try:
            summary = self._call_model(
                "Podsumowanie rozmowy pomocniczej",
                self.moderator_model,
                build_moderator_prompt(self.idea, previous_turns),
                moderator=True,
            )
        except Exception as exc:
            if self._cancel.is_set():
                raise
            summary = (
                "Podsumowanie pomocnicze (bez osobnego wywołania moderatora):\n\n"
                + "\n\n".join(f"## {name}\n{text}" for name, text in previous_turns)
                + f"\n\nNie udało się wygenerować dodatkowej syntezy: {str(exc)[:240]}"
            )
        return summary, ""

    def run(self) -> None:
        try:
            root = self.project.require_root()
            self.activity.emit("Sprawdzam dostępność skonfigurowanych modeli Ollama.")
            available_models = self.client.list_models()
            requested_count = 2 if self.workflow_mode == "helper_chat" else 3
            try:
                self.participant_models, self.moderator_model = resolve_brainstorm_models(
                    requested_count, available_models, self.main_model, self.helper_model,
                    self.participant_models, self.moderator_model,
                )
            except ValueError as exc:
                raise RuntimeError(str(exc)) from exc
            self.models_resolved.emit(list(self.participant_models), self.moderator_model)
            project_context, images = self._build_project_context()
            if self.workflow_mode == "helper_chat":
                summary, brief_path = self._run_helper_chat(project_context)
            else:
                summary, brief_path = self._run_product_design_workshop(project_context, images)

            task_id = self.task_id
            tasks_dir = self.project.memory_dir / "tasks" if self.project.memory_dir else root / ".agent" / "tasks"
            tasks_dir.mkdir(parents=True, exist_ok=True)
            record = {
                "task_id": task_id,
                "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "kind": "product_design_workshop" if self.workflow_mode == "product_design" else "inline_helper_discussion",
                "workflow_mode": self.workflow_mode,
                "idea": self.idea,
                "models": {
                    "participants": self.participant_models,
                    "product_owner": self.participant_models[0] if self.workflow_mode == "product_design" else self.moderator_model,
                    "moderator": self.moderator_model,
                },
                "agent_count": 3 if self.workflow_mode == "product_design" else 2,
                "debate_rounds": 1,
                "turns": self.turns,
                "summary": summary,
                "product_brief": brief_path,
                "workshop_documents": (
                    {
                        "product_brief": ".agent/PRODUCT_BRIEF.md",
                        "technical_blueprint": ".agent/TECHNICAL_BLUEPRINT.md",
                        "mvp_roadmap": ".agent/MVP_ROADMAP.md",
                    }
                    if self.workflow_mode == "product_design" else {}
                ),
            }
            (tasks_dir / f"{task_id}_brainstorm.json").write_text(
                json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            self.project.update_state(last_task=f"Warsztat produktu: {self.idea[:300]}")
            self.project.append_changelog(
                f"Zakończono {'warsztat produktu' if self.workflow_mode == 'product_design' else 'rozmowę pomocniczą'}. "
                f"Zapis: `.agent/tasks/{task_id}_brainstorm.json`."
            )
            self.completed.emit(task_id)
        except Exception as exc:
            try:
                root = self.project.require_root()
                tasks_dir = self.project.memory_dir / "tasks" if self.project.memory_dir else root / ".agent" / "tasks"
                tasks_dir.mkdir(parents=True, exist_ok=True)
                partial = {
                    "task_id": self.task_id,
                    "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "kind": "product_design_workshop" if self.workflow_mode == "product_design" else "inline_helper_discussion",
                    "status": "failed_or_cancelled",
                    "idea": self.idea,
                    "models": {"participants": self.participant_models, "moderator": self.moderator_model},
                    "agent_count": 3 if self.workflow_mode == "product_design" else 2,
                    "turns": self.turns,
                    "error": str(exc),
                }
                (tasks_dir / f"{self.task_id}_brainstorm_partial.json").write_text(
                    json.dumps(partial, ensure_ascii=False, indent=2), encoding="utf-8"
                )
            except Exception:
                pass
            self.failed.emit(str(exc))

