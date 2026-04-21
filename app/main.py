from __future__ import annotations

import argparse
import json
import logging
from dataclasses import asdict, is_dataclass
from datetime import datetime
from enum import Enum
import sys

from app.daemon.service import build_daemon
from app.types import TaskStatus

logger = logging.getLogger(__name__)


def _serialise(obj: object) -> object:
    """Recursively convert dataclasses and enums to JSON-safe primitives."""
    if is_dataclass(obj) and not isinstance(obj, type):
        return {k: _serialise(v) for k, v in asdict(obj).items()}
    if isinstance(obj, Enum):
        return obj.value
    if isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, list):
        return [_serialise(item) for item in obj]
    if isinstance(obj, dict):
        return {k: _serialise(v) for k, v in obj.items()}
    return obj


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Smart Local Agent command interface")
    parser.add_argument("--command", help="Text command to execute")
    parser.add_argument("--audio", action="store_true", help="Listen for a spoken command")
    parser.add_argument("--once", action="store_true", help="Stop after a single audio command")
    parser.add_argument("--json", action="store_true", help="Print full result as JSON")
    args = parser.parse_args(argv)

    if not args.command and not args.audio:
        parser.error("one of --command or --audio is required")

    daemon = build_daemon()
    daemon.start()

    try:
        if args.command:
            result = daemon.process_text_command(args.command)
            if args.json:
                print(json.dumps(_serialise(result), indent=2, default=str))
            else:
                print(result.reply)
            return 0 if result.task.status.value == "success" else 1

        # Audio mode — run voice_loop.run_once() in a loop
        import signal
        from threading import Event as _StopEvent
        stop = _StopEvent()

        def _handle_sigint(sig: int, frame: object) -> None:
            logger.info("Interrupted — stopping voice loop")
            stop.set()

        signal.signal(signal.SIGINT, _handle_sigint)

        while not stop.is_set():
            result = daemon.voice_loop.run_once(stop_event=stop)
            if result is not None:
                if args.json:
                    print(json.dumps(_serialise(result), indent=2, default=str))
                else:
                    print(result.reply)
            if args.once:
                break

        return 0

    finally:
        daemon.stop()


if __name__ == "__main__":
    sys.exit(main())