# Copyright IBM Corp. 2026.
"""
Entry point for  python3 -m console_listener

Starts the Flask web server and the z/OS operator command listener.

Usage
-----
  python3 -m console_listener
  python3 -m console_listener --host 0.0.0.0 --port 8080 --output /some/other/path

State blocks go to stdout unless --output is given.
"""

import argparse

from console_listener.app import serve


def main():
    parser = argparse.ArgumentParser(
        prog="console-listener",
        description="Flask server with a z/OS operator MODIFY command listener",
    )
    parser.add_argument(
        "--host",
        default="0.0.0.0",
        help="Address to bind the web server to (default: 0.0.0.0)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8080,
        help="Port for the web server (default: 8080)",
    )
    parser.add_argument(
        "--output",
        default=None,
        metavar="FILE",
        help="File to append state to (default: stdout)",
    )
    args = parser.parse_args()

    serve(host=args.host, port=args.port, output_file=args.output)


if __name__ == "__main__":
    main()
