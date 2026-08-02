from __future__ import annotations

import asyncio
import json
import platform
import re
import subprocess
import threading
import time
import uuid

from waiterm.config import settings
from waiterm.llm.llama_cpp_provider import LlamaCppProvider
from waiterm.llm.model_manager import CATALOG
from waiterm.logging_setup import logger
from waiterm.parser.command_parser import CommandParser, CommandType
from waiterm.search.rag_pipeline import RagPipeline

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[a-zA-Z]|\x1b\].*?(?:\x07|\x1b\\)")


def strip_ansi(text: str) -> str:
    """Retire les séquences d'échappement ANSI/OSC pour un affichage lisible en bulle."""
    return ANSI_RE.sub("", text)


def _default_shell() -> str:
    if settings.shell:
        return settings.shell
    if platform.system() == "Windows":
        return "pwsh.exe"
    import os

    return os.environ.get("SHELL", "/bin/bash")


class PersistentShell:
    """
    Shell persistant (cwd et variables d'environnement conservés entre les
    commandes) piloté par pipes, sans PTY. Chaque commande est suivie d'un
    marqueur unique pour savoir où s'arrête sa sortie.
    """

    def __init__(self, shell_cmd: str | None = None) -> None:
        self.shell_cmd = shell_cmd or _default_shell()
        self._proc = subprocess.Popen(
            [self.shell_cmd],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        self._lock = threading.Lock()
        # -p (POSIX, supporté par BSD ls sur macOS ET GNU ls sur Linux) ajoute
        # un "/" à la fin des noms de dossiers, sans autre marqueur (*, @, ...).
        # Une fonction shell est utilisée plutôt qu'un alias : les alias ne
        # s'appliquent pas en shell non-interactif (notre cas, piloté par pipes).
        self.run("ls() { command ls -p \"$@\"; }")

    def run(self, command: str, timeout: float = 45.0) -> str:
        if not command.strip():
            return ""
        marker = f"__WAITERM_DONE_{uuid.uuid4().hex}__"
        with self._lock:
            try:
                self._proc.stdin.write(command + "\n")
                self._proc.stdin.write(f"echo {marker}\n")
                self._proc.stdin.flush()
            except (BrokenPipeError, ValueError) as e:
                return f"[shell fermé: {e}]"

            lines: list[str] = []
            deadline = time.time() + timeout
            while time.time() < deadline:
                line = self._proc.stdout.readline()
                if not line:
                    break
                if marker in line:
                    break
                lines.append(line.rstrip("\n"))
            else:
                lines.append(f"[timeout après {timeout}s]")

            return strip_ansi("\n".join(lines))

    def close(self) -> None:
        if self._proc.poll() is None:
            try:
                self._proc.stdin.write("exit\n")
                self._proc.stdin.flush()
            except Exception:  # noqa: BLE001
                pass
            self._proc.terminate()


class Api:
    def __init__(self) -> None:
        self.parser = CommandParser()
        self.shell = PersistentShell()
        self.llm = LlamaCppProvider()
        self.rag = RagPipeline(llm=self.llm)
        self.window = None  # renseigné après création de la fenêtre (desktop.py)

    def set_window(self, window) -> None:
        self.window = window

    def _push_js(self, code: str) -> None:
        """Exécute du JS côté page pendant qu'un appel Python est en cours
        (utilisé pour pousser la progression de téléchargement en temps réel,
        indépendamment de la Promise JS qui attend la fin de l'appel)."""
        if self.window is None:
            return
        try:
            self.window.evaluate_js(code)
        except Exception:  # noqa: BLE001
            pass

    # --- Entrée principale (shell / question / génération de commande) -----

    def handle_input(self, raw: str) -> dict:
        parsed = self.parser.parse(raw)
        try:
            if parsed.type == CommandType.SHELL:
                output = self.shell.run(parsed.payload)
                return {"kind": "shell", "text": output}

            if parsed.type in (CommandType.ASK, CommandType.GENERATE_CMD):
                # Le modèle actif peut ne pas encore être téléchargé : on le
                # télécharge maintenant (avec progression visible) plutôt que
                # de laisser l'utilisateur attendre sans indication.
                self._ensure_model_downloaded(self.llm.model_name)

            if parsed.type == CommandType.ASK:
                result = asyncio.run(self.rag.answer(parsed.payload))
                return {
                    "kind": "answer",
                    "text": result["answer"],
                    "sources": result["sources"],
                }

            if parsed.type == CommandType.GENERATE_CMD:
                suggestion = asyncio.run(
                    self.rag.generate_shell_command(
                        parsed.payload, os_hint=platform.system()
                    )
                )
                return {"kind": "suggestion", "text": suggestion}

            return {"kind": "error", "text": "Type de commande inconnu."}

        except Exception as e:  # noqa: BLE001
            logger.exception("Erreur handle_input")
            return {"kind": "error", "text": str(e)}

    # --- Gestion des modèles (sélecteur custom côté UI) ---------------------

    def list_models(self) -> list[dict]:
        models = []
        for name, spec in CATALOG.items():
            path = settings.models_dir / spec.filename
            models.append(
                {
                    "name": name,
                    "size_label": spec.size_label,
                    "downloaded": path.exists(),
                    "active": name == self.llm.model_name,
                }
            )
        return models

    def select_model(self, name: str) -> dict:
        if name not in CATALOG:
            return {"ok": False, "error": f"Modèle inconnu: {name}"}
        path = settings.models_dir / CATALOG[name].filename
        if not path.exists():
            return {"ok": False, "error": "Modèle non téléchargé."}
        self.llm.set_model(name)
        return {"ok": True}

    def _ensure_model_downloaded(self, name: str) -> None:
        spec = CATALOG.get(name)
        if spec is None:
            return
        path = settings.models_dir / spec.filename
        if path.exists():
            return
        self.download_model(name)

    def download_model(self, name: str) -> dict:
        """
        Télécharge un modèle GGUF en streaming, en poussant la progression (%)
        au front-end via evaluate_js pendant le téléchargement — à la fois
        sur la barre de progression du sélecteur, et sur le statut du message
        "en cours" du chat (si un des deux existe côté page).
        """
        spec = CATALOG.get(name)
        if spec is None:
            return {"ok": False, "error": f"Modèle inconnu: {name}"}

        path = settings.models_dir / spec.filename
        if path.exists():
            return {"ok": True, "already": True}

        try:
            import requests

            try:
                from huggingface_hub import hf_hub_url

                url = hf_hub_url(repo_id=spec.repo_id, filename=spec.filename)
            except ImportError:
                url = f"https://huggingface.co/{spec.repo_id}/resolve/main/{spec.filename}"

            settings.models_dir.mkdir(parents=True, exist_ok=True)
            tmp_path = path.with_suffix(path.suffix + ".part")

            logger.info("Téléchargement du modèle '%s' depuis %s", name, url)
            with requests.get(url, stream=True, timeout=30) as r:
                r.raise_for_status()
                total = int(r.headers.get("Content-Length", 0)) or None
                downloaded = 0
                last_pct = -1
                with open(tmp_path, "wb") as f:
                    for chunk in r.iter_content(chunk_size=1024 * 1024):
                        if not chunk:
                            continue
                        f.write(chunk)
                        downloaded += len(chunk)
                        if total:
                            pct = int(downloaded * 100 / total)
                            if pct != last_pct:
                                last_pct = pct
                                self._push_js(
                                    f"window.updateDownloadProgress && "
                                    f"window.updateDownloadProgress({json.dumps(name)}, {pct})"
                                )
                                self._push_js(
                                    f"window.setPendingLabel && window.setPendingLabel("
                                    f"'Téléchargement du modèle: {pct}%')"
                                )

            tmp_path.rename(path)
            logger.info("Modèle '%s' téléchargé: %s", name, path)
            self._push_js(
                f"window.modelDownloadComplete && window.modelDownloadComplete({json.dumps(name)})"
            )
            self._push_js("window.setPendingLabel && window.setPendingLabel('En cours...')")
            return {"ok": True}

        except Exception as e:  # noqa: BLE001
            logger.exception("Erreur téléchargement modèle '%s'", name)
            self._push_js(
                f"window.modelDownloadError && window.modelDownloadError("
                f"{json.dumps(name)}, {json.dumps(str(e))})"
            )
            return {"ok": False, "error": str(e)}
