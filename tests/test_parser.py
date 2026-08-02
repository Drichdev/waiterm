import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from waiterm.parser.command_parser import CommandParser, CommandType  # noqa: E402


def test_shell_ls():
    p = CommandParser()
    result = p.parse("ls -la")
    assert result.type == CommandType.SHELL
    assert result.payload == "ls -la"


def test_ask_prefix():
    p = CommandParser()
    result = p.parse("? qui a inventé la presse à imprimer")
    assert result.type == CommandType.ASK
    assert result.payload == "qui a inventé la presse à imprimer"


def test_ask_question_mark_suffix():
    p = CommandParser()
    result = p.parse("Quelle est la plus haute montagne du monde ?")
    assert result.type == CommandType.ASK


def test_generate_cmd_prefix():
    p = CommandParser()
    result = p.parse("gen fais un backup du dossier logs en tar.gz")
    assert result.type == CommandType.GENERATE_CMD
    assert result.payload.startswith("fais un backup")


def test_empty_input():
    p = CommandParser()
    result = p.parse("   ")
    assert result.type == CommandType.SHELL
    assert result.payload == ""


if __name__ == "__main__":
    test_shell_ls()
    test_ask_prefix()
    test_ask_question_mark_suffix()
    test_generate_cmd_prefix()
    test_empty_input()
    print("Tous les tests sont passés.")
