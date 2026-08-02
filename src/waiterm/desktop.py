from __future__ import annotations

from pathlib import Path

import webview

from waiterm.webui.bridge import Api

WEBUI_DIR = Path(__file__).parent / "webui"


def main() -> None:
    api = Api()

    window = webview.create_window(
        title="waiterm",
        url=str(WEBUI_DIR / "index.html"),
        js_api=api,
        width=1150,
        height=740,
        min_size=(700, 420),
        background_color="#0c0c0e",
    )
    api.set_window(window)

    def _on_closed() -> None:
        api.shell.close()

    window.events.closed += _on_closed

    # webview.start() DOIT rester dans le thread principal (impératif sur macOS/Cocoa).
    webview.start()


if __name__ == "__main__":
    main()
