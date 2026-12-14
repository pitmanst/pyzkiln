# Copyright IBM Corp. 2026.
"""
Flask web application with operator-controlled maintenance mode.

The main thread runs the (non-threaded) Flask server. A worker thread
runs the ModifyListener, which waits for z/OS operator commands:

    F jobname,APPL=MAINT ON    -> every route except /health returns 503
    F jobname,APPL=MAINT OFF   -> normal service resumes
    F jobname,APPL=STATUS      -> state block written to stdout
    P jobname                  -> listener stops and the server shuts down
"""

import os
import signal
import threading
from typing import Optional

from flask import Flask, request

from console_listener import ModifyListener


def create_app(listener: ModifyListener) -> Flask:
    """Build the Flask app. Every route except /health honours listener.maintenance."""
    app = Flask(__name__)

    @app.before_request
    def maintenance_gate():
        if listener.maintenance.is_set() and request.path != "/health":
            return "Service in maintenance\n", 503

    @app.get("/")
    def index():
        return "Hello from Flask on z/OS\n"

    @app.get("/health")
    def health():
        return "OK\n"

    return app


def serve(host: str = "0.0.0.0", port: int = 8080, output_file: Optional[str] = None) -> None:
    """Run the web server and the console listener until the listener stops."""
    # Constructed on the main thread so the SIGTERM handler registers correctly.
    listener = ModifyListener(output_file)
    app = create_app(listener)

    def run_listener() -> None:
        try:
            listener.run()
        finally:
            # app.run() blocks the main thread and has no stop handle, so
            # interrupt it the way Ctrl-C would. Flask then returns cleanly.
            os.kill(os.getpid(), signal.SIGINT)

    worker = threading.Thread(target=run_listener, name="modify-listener")
    worker.start()
    try:
        app.run(host=host, port=port, threaded=False)
    finally:
        worker.join()
