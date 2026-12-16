"""Rank4 Studio standalone desktop application (pywebview).

Launches Rank4 Studio in a native Windows WebView2 window backed by an
in-process ephemeral loopback port (port=0), avoiding any port conflicts
and shutting down automatically when the window is closed.
"""

from __future__ import annotations

import os
import threading

import webview

from server import StudioApp, create_http_server


def run_desktop_app() -> None:
    app = StudioApp()
    httpd = create_http_server(app, host="127.0.0.1", port=0)
    actual_port = httpd.server_address[1]
    url = f"http://127.0.0.1:{actual_port}/#/play"

    srv_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    srv_thread.start()
    try:
        webview.create_window(
            "Rank4 Studio",
            url=url,
            width=1440,
            height=900,
            min_size=(1000, 680),
            background_color="#0f172a",
        )
        webview.start()
    finally:
        try:
            httpd.shutdown()
            httpd.server_close()
        finally:
            os._exit(0)


if __name__ == "__main__":
    run_desktop_app()
