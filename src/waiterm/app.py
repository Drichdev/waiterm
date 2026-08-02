from __future__ import annotations

import asyncio
import platform
from pathlib import Path

from textual.app import App, ComposeResult
from textual.containers import Vertical
from textual.widgets import Footer, Header, Input, RichLog

from waiterm.config import settings
from waiterm.llm.llama_cpp_provider import LlamaCppProvider
from waiterm.logging_setup import logger
from waiterm.parser.command_parser import CommandParser, CommandType
from waiterm.search.rag_pipeline import RagPipeline
from waiterm.shell.pty_shell import AsyncPtyShell

CSS_PATH = Path(__file__).parent / "ui" / "styles.tcss"


class WaitermApp(App):
    CSS_PATH = str(CSS_PATH)
    BINDINGS = [
        ("ctrl+l", "clear_log", "Effacer"),
        ("ctrl+c", "interrupt_shell", "Interrompre (SIGINT)"),
        ("ctrl+q", "quit", "Quitter"),
    ]

    def __init__(self) -> None:
        super().__init__()
        self.parser = CommandParser()
        self.pty = AsyncPtyShell()
        self.llm = LlamaCppProvider()
        self.rag = RagPipeline(llm=self.llm)
        self._pending_suggestion: str | None = None

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Vertical():
            yield RichLog(id="terminal-log", wrap=True, markup=True, highlight=True)
        yield Input(
            placeholder="Commande shell, ou '? question...' , ou 'gen ...' pour générer une commande",
            id="command-input",
        )
        yield Footer()

    async def on_mount(self) -> None:
        log = self.query_one("#terminal-log", RichLog)
        log.write(f"[bold cyan]waiterm[/] — {platform.system()} — modèle par défaut: "
                   f"[bold]{settings.default_model}[/]")
        log.write("[dim]Astuce : tape '? qui a inventé la presse à imprimer' pour interroger Wikipédia.[/dim]\n")

        await self.pty.start()
        self.run_worker(self._stream_pty_output(), exclusive=False)
        self.query_one("#command-input", Input).focus()

    async def _stream_pty_output(self) -> None:
        log = self.query_one("#terminal-log", RichLog)
        async for chunk in self.pty.stream():
            log.write(chunk, expand=True)

    async def on_input_submitted(self, event: Input.Submitted) -> None:
        raw = event.value
        event.input.value = ""
        if not raw.strip():
            return

        parsed = self.parser.parse(raw)
        log = self.query_one("#terminal-log", RichLog)

        if parsed.type == CommandType.SHELL:
            log.write(f"[shell-echo]$ {parsed.payload}[/shell-echo]")
            await self.pty.send(parsed.payload)

        elif parsed.type == CommandType.ASK:
            log.write(f"[bold]? {parsed.payload}[/bold]")
            self.run_worker(self._handle_ask(parsed.payload), exclusive=False)

        elif parsed.type == CommandType.GENERATE_CMD:
            log.write(f"[bold]gen> {parsed.payload}[/bold]")
            self.run_worker(self._handle_generate_cmd(parsed.payload), exclusive=False)

    async def _handle_ask(self, question: str) -> None:
        log = self.query_one("#terminal-log", RichLog)
        log.write("[dim]Recherche en cours (Wikipédia -> rerank -> LLM local)...[/dim]")
        try:
            result = await self.rag.answer(question)
        except Exception as e:  # noqa: BLE001
            logger.exception("Erreur pipeline RAG")
            log.write(f"[bold red]Erreur:[/bold red] {e}")
            return

        log.write(f"[ask-answer]{result['answer']}[/ask-answer]")
        for src in result["sources"]:
            log.write(
                f"  [ask-source]source: {src['title']} "
                f"(score={src['score']:.2f}) — {src['url']}[/ask-source]"
            )
        log.write("")

    async def _handle_generate_cmd(self, request: str) -> None:
        log = self.query_one("#terminal-log", RichLog)
        try:
            suggestion = await self.rag.generate_shell_command(
                request, os_hint=platform.system()
            )
        except Exception as e:  # noqa: BLE001
            logger.exception("Erreur génération de commande")
            log.write(f"[bold red]Erreur:[/bold red] {e}")
            return

        self._pending_suggestion = suggestion
        log.write(f"[bold yellow]Commande proposée:[/bold yellow] {suggestion}")
        log.write("[dim]Entrée = exécuter, ou tape autre chose pour annuler/modifier.[/dim]")

        input_widget = self.query_one("#command-input", Input)
        input_widget.value = suggestion
        input_widget.focus()

    def action_clear_log(self) -> None:
        self.query_one("#terminal-log", RichLog).clear()

    async def action_interrupt_shell(self) -> None:
        await self.pty.send_raw_keys("\x03")  # Ctrl-C

    async def on_unmount(self) -> None:
        await self.pty.close()


def main() -> None:
    WaitermApp().run()


if __name__ == "__main__":
    main()
