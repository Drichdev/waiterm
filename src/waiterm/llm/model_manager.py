from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from huggingface_hub import hf_hub_download

from waiterm.config import settings
from waiterm.logging_setup import logger


@dataclass(frozen=True)
class ModelSpec:
    repo_id: str
    filename: str
    chat_format: str  # format de prompt attendu par llama-cpp-python
    size_label: str  # taille indicative affichée dans le sélecteur (quantization Q4_K_M)


CATALOG: dict[str, ModelSpec] = {
    "qwen2.5-0.5b-instruct": ModelSpec(
        repo_id="Qwen/Qwen2.5-0.5B-Instruct-GGUF",
        filename="qwen2.5-0.5b-instruct-q4_k_m.gguf",
        chat_format="qwen",
        size_label="~400 Mo",
    ),
    "qwen2.5-1.5b-instruct": ModelSpec(
        repo_id="Qwen/Qwen2.5-1.5B-Instruct-GGUF",
        filename="qwen2.5-1.5b-instruct-q4_k_m.gguf",
        chat_format="qwen",
        size_label="~1.0 Go",
    ),
    "tinyllama-1.1b-chat": ModelSpec(
        repo_id="TheBloke/TinyLlama-1.1B-Chat-v1.0-GGUF",
        filename="tinyllama-1.1b-chat-v1.0.Q4_K_M.gguf",
        chat_format="chatml",
        size_label="~670 Mo",
    ),
    "phi-3-mini-4k-instruct": ModelSpec(
        repo_id="microsoft/Phi-3-mini-4k-instruct-gguf",
        filename="Phi-3-mini-4k-instruct-q4.gguf",
        chat_format="chatml",
        size_label="~2.3 Go",
    ),
}


def ensure_model(name: str | None = None) -> tuple[Path, ModelSpec]:
    """
    Vérifie que le modèle demandé est présent localement, le télécharge sinon.
    Retourne (chemin_local, spec_modele).
    """
    name = name or settings.default_model
    if name not in CATALOG:
        raise ValueError(
            f"Modèle '{name}' inconnu. Modèles disponibles: {', '.join(CATALOG)}"
        )
    spec = CATALOG[name]
    local_path = settings.models_dir / spec.filename

    if local_path.exists():
        logger.info("Modèle '%s' déjà présent: %s", name, local_path)
        return local_path, spec

    logger.info("Téléchargement du modèle '%s' (%s)...", name, spec.repo_id)
    downloaded_path = hf_hub_download(
        repo_id=spec.repo_id,
        filename=spec.filename,
        local_dir=str(settings.models_dir),
    )
    logger.info("Modèle téléchargé: %s", downloaded_path)
    return Path(downloaded_path), spec


def list_available_models() -> list[str]:
    return list(CATALOG.keys())
