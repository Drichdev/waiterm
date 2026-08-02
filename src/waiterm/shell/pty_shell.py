from __future__ import annotations

import asyncio
import os
import platform
from concurrent.futures import ThreadPoolExecutor

import pexpect

from waiterm.config import settings
from waiterm.logging_setup import logger


def _default_shell() -> str:
    if settings.shell:
        return settings.shell
    if platform.system() == "Windows":
        return "pwsh.exe"
    return os.environ.get("SHELL", "/bin/bash")


class AsyncPtyShell:
    """Pilote un shell interactif dans un PTY, de façon non bloquante pour asyncio."""

    def __init__(self, shell_cmd: str | None = None) -> None:
        self.shell_cmd = shell_cmd or _default_shell()
        self._child: pexpect.spawn | None = None
        self._queue: asyncio.Queue[str | None] = asyncio.Queue()
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="pty")
        self._reader_task: asyncio.Task | None = None
        self._closed = False

    async def start(self) -> None:
        loop = asyncio.get_running_loop()

        def _spawn() -> pexpect.spawn:
            child = pexpect.spawn(
                self.shell_cmd,
                encoding="utf-8",
                dimensions=(settings.pty_rows, settings.pty_cols),
                cwd=str(os.getcwd()),
                timeout=None,
            )
            return child

        self._child = await loop.run_in_executor(self._executor, _spawn)
        logger.info("PTY shell démarré: %s", self.shell_cmd)
        self._reader_task = asyncio.create_task(self._read_loop())

    async def _read_loop(self) -> None:
        """Boucle de lecture bloquante déportée dans un thread, republiée en asyncio."""
        assert self._child is not None
        loop = asyncio.get_running_loop()

        def _read_chunk() -> str | None:
            try:
                # read_nonblocking avec un petit timeout pour rester réactif
                return self._child.read_nonblocking(size=4096, timeout=0.2)
            except pexpect.TIMEOUT:
                return ""
            except pexpect.EOF:
                return None

        while not self._closed:
            chunk = await loop.run_in_executor(self._executor, _read_chunk)
            if chunk is None:
                await self._queue.put(None)
                break
            if chunk:
                await self._queue.put(chunk)

    async def send(self, command: str) -> None:
        """Envoie une commande (ou du texte brut) au shell, comme si elle était tapée."""
        if not self._child:
            raise RuntimeError("Le shell n'a pas été démarré (appeler start() d'abord).")
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(self._executor, self._child.sendline, command)

    async def send_raw_keys(self, data: str) -> None:
        """Pour les touches spéciales (Ctrl-C, flèches...) sans retour à la ligne."""
        if not self._child:
            raise RuntimeError("Le shell n'a pas été démarré.")
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(self._executor, self._child.send, data)

    async def resize(self, rows: int, cols: int) -> None:
        if self._child:
            self._child.setwinsize(rows, cols)

    async def stream(self):
        """Générateur asynchrone de sortie du shell, à consommer par l'UI."""
        while True:
            chunk = await self._queue.get()
            if chunk is None:
                logger.info("PTY shell terminé (EOF).")
                return
            yield chunk

    async def close(self) -> None:
        self._closed = True
        if self._child and self._child.isalive():
            self._child.close(force=True)
        self._executor.shutdown(wait=False)
