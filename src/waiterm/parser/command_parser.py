from __future__ import annotations

import re
import shutil
from dataclasses import dataclass
from enum import Enum, auto

SHELL_BUILTINS = {
    "cd", "exit", "export", "alias", "unalias", "history", "pwd", "echo",
    "source", "unset", "set", "jobs", "fg", "bg", "type", "which", "clear",
}

QUESTION_WORDS_FR = (
    "qui", "quoi", "quand", "où", "ou", "comment", "pourquoi", "combien",
    "quel", "quelle", "quels", "quelles", "explique", "explique-moi",
)
QUESTION_WORDS_EN = (
    "who", "what", "when", "where", "why", "how", "which", "explain",
)


class CommandType(Enum):
    SHELL = auto()        # exécuter tel quel dans le PTY
    ASK = auto()          # question -> pipeline RAG (wikipedia/web + LLM)
    GENERATE_CMD = auto() # langage naturel -> LLM doit produire une commande shell


@dataclass
class ParsedInput:
    type: CommandType
    payload: str  # texte nettoyé (sans préfixe) à transmettre à l'étape suivante


class CommandParser:
    def __init__(self) -> None:
        pass

    def parse(self, raw: str) -> ParsedInput:
        text = raw.strip()

        if not text:
            return ParsedInput(CommandType.SHELL, text)

        # 1. Préfixes explicites
        for prefix in ("? ", "ask "):
            if text.lower().startswith(prefix):
                return ParsedInput(CommandType.ASK, text[len(prefix):].strip())
        if text.startswith("?"):
            return ParsedInput(CommandType.ASK, text[1:].strip())

        for prefix in ("! ", "run "):
            if text.lower().startswith(prefix):
                return ParsedInput(CommandType.SHELL, text[len(prefix):].strip())

        for prefix in ("gen ", "cmd ", "génère "):
            if text.lower().startswith(prefix):
                return ParsedInput(CommandType.GENERATE_CMD, text[len(prefix):].strip())

        # 2. Premier mot = exécutable connu ou builtin -> shell
        first_word = text.split()[0]
        if first_word in SHELL_BUILTINS or shutil.which(first_word):
            return ParsedInput(CommandType.SHELL, text)

        # 3. Marqueurs de question en langage naturel
        lowered = text.lower()
        starts_with_question_word = lowered.split()[0].strip("?,.") in (
            QUESTION_WORDS_FR + QUESTION_WORDS_EN
        )
        looks_like_question = (
            text.endswith("?")
            or starts_with_question_word
            or len(text.split()) >= 6  # phrase longue -> probablement du langage naturel
        )
        if looks_like_question:
            return ParsedInput(CommandType.ASK, text)

        # 4. Par défaut : on tente quand même comme commande shell
        return ParsedInput(CommandType.SHELL, text)
