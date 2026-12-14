# Copyright IBM Corp. 2026.
"""
console_listener — z/OS operator MODIFY command listener.

Run the application (Flask server + listener)::

    python3 -m console_listener

The listener can also be used on its own::

    from console_listener import ModifyListener
    listener = ModifyListener()        # state goes to stdout
    listener.run()
"""

import sys
import time
import signal
import threading
from typing import Optional

from console_listener._console import wait_for_command, wto_reply, CC_MODIFY, CC_STOP


class ModifyListener:
    """
    Listens for z/OS operator MODIFY commands and writes state to stdout.

    Parameters
    ----------
    output_file : str, optional
        Path to a file to append state to instead of stdout.

    Attributes
    ----------
    maintenance : threading.Event
        Set while the web app is in maintenance mode. The Flask app reads it.

    Supported commands (issued as  F jobname,APPL=<cmd>  via BPXBATCH):
        MAINT ON            — put the web app in maintenance mode
        MAINT OFF           — resume normal service
        STATUS  / DISPLAY   — write current state
        STOP                — orderly shutdown
    """

    def __init__(self, output_file: Optional[str] = None):
        self.output_file  = output_file
        self.maintenance  = threading.Event()
        self._running     = True
        self._start_time  = time.time()
        self._iterations  = 0
        self._last_cmd    = ""
        # signal.signal() must run on the main thread, so register here
        # (constructed on the main thread) rather than in run().
        signal.signal(signal.SIGTERM, self._handle_sigterm)

    # ----------------------------------------------------------------
    # Output
    # ----------------------------------------------------------------

    def _write_state(self, trigger: str) -> None:
        """Write a state block to stdout, or append it to output_file."""
        ts     = time.strftime("%Y-%m-%d %H:%M:%S")
        uptime = int(time.time() - self._start_time)
        sep    = "-" * 60

        lines = (
            f"{sep}\n"
            f"Timestamp  : {ts}\n"
            f"Trigger    : {trigger}\n"
            f"Uptime(s)  : {uptime}\n"
            f"Iterations : {self._iterations}\n"
            f"Last cmd   : {self._last_cmd or '(none)'}\n"
            f"{sep}\n"
        )

        if self.output_file is None:
            sys.stdout.write(lines)
            sys.stdout.flush()
            return

        try:
            with open(self.output_file, "a") as fh:
                fh.write(lines)
        except OSError as exc:
            print(f"[console_listener] write_state failed: {exc}", file=sys.stderr)

    # ----------------------------------------------------------------
    # Command processing
    # ----------------------------------------------------------------

    def _process_command(self, cmd: str) -> bool:
        """
        Handle one MODIFY command string.
        Returns True to keep running, False to stop.
        """
        self._last_cmd = cmd
        upper = cmd.strip().upper()

        if upper == "MAINT ON":
            self.maintenance.set()
            self._write_state("MODIFY/MAINT ON")
            wto_reply("MAINTENANCE ON")
            return True

        if upper == "MAINT OFF":
            self.maintenance.clear()
            self._write_state("MODIFY/MAINT OFF")
            wto_reply("MAINTENANCE OFF")
            return True

        if upper in ("STATUS", "DISPLAY"):
            self._write_state(upper)
            wto_reply("STATE WRITTEN")
            return True

        if upper == "STOP":
            self._write_state("MODIFY/STOP - shutting down")
            wto_reply("SHUTTING DOWN")
            return False

        # Unknown command — log it but stay up
        self._write_state(f"MODIFY/UNKNOWN ({cmd})")
        wto_reply("UNKNOWN COMMAND")
        return True

    # ----------------------------------------------------------------
    # Signal handling
    # ----------------------------------------------------------------

    def _handle_sigterm(self, signum, frame):
        self._running = False

    # ----------------------------------------------------------------
    # Main loop
    # ----------------------------------------------------------------

    def run(self) -> None:
        """Block and process MODIFY commands until STOP or SIGTERM."""
        self._start_time = time.time()
        self._iterations = 0
        self._last_cmd   = ""

        last_heartbeat = 0.0

        self._write_state("STARTUP")

        while self._running:
            self._iterations += 1

            cmd_type, text = wait_for_command()

            if cmd_type == CC_MODIFY:
                if not self._process_command(text):
                    self._running = False

            elif cmd_type == CC_STOP:
                # Operator issued  P jobname
                self._running = False

            # Heartbeat — at most once per second
            now = time.time()
            if self._running and now - last_heartbeat >= 1.0:
                last_heartbeat = now
                self._write_state("HEARTBEAT")

        self._write_state("SHUTDOWN")

