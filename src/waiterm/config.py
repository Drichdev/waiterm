from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="WAITERM_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Dossiers ---
    models_dir: Path = Field(default=Path("./models"))

    # --- LLM local (llama.cpp) ---
    default_model: str = Field(default="qwen2.5-0.5b-instruct")
    llm_ctx_size: int = Field(default=4096)
    llm_max_tokens: int = Field(default=512)
    llm_temperature: float = Field(default=0.3)
    llm_n_threads: int | None = Field(default=None)  # None -> auto (os.cpu_count())
    llm_n_gpu_layers: int = Field(default=0)  # >0 si GPU/Metal dispo

    # --- Recherche / RAG ---
    embedding_model: str = Field(
        default="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    )
    wiki_lang: str = Field(default="fr")
    max_presearch_docs: int = Field(default=8)
    max_context_docs: int = Field(default=3)
    min_relevance_score: float = Field(default=0.30)
    enable_web_fallback: bool = Field(default=True)

    # --- Shell / PTY ---
    shell: str | None = Field(default=None)  # sinon $SHELL / valeur par OS
    pty_cols: int = Field(default=120)
    pty_rows: int = Field(default=32)

    # --- Logs ---
    log_level: str = Field(default="INFO")
    log_file: Path = Field(default=Path("./waiterm.log"))

    def ensure_dirs(self) -> None:
        self.models_dir.mkdir(parents=True, exist_ok=True)
        self.log_file.parent.mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.ensure_dirs()
