import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from .desktop import note_text, save_note
from .provider import generate


def load_environment():
    path = Path(".env")
    if path.exists():
        content = path.read_text(encoding="utf-8-sig")
        entries = re.finditer(
            r"""^[ \t]*(?:export[ \t]+)?([A-Za-z_]\w*)[ \t]*=[ \t]*(?:"([^"]*)"|'([^']*)'|([^#\n]*))""",
            content, re.MULTILINE)
        for entry in entries:
            key, double, single, bare = entry.groups()
            value = next(v for v in (double, single, bare) if v is not None)
            os.environ.setdefault(key, value.strip() if bare is not None else value)


def main():
    parser = argparse.ArgumentParser(description="Run a Windows desktop task or preview a note.")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--desktop", action="store_true", help="perform a supported desktop action")
    modes.add_argument("--save", action="store_true", help="offer to save the preview")
    modes.add_argument("--voice", action="store_true", help="hold F8 to dictate and review a desktop task")
    modes.add_argument("--window", action="store_true", help="select a window for typed and spoken commands")
    modes.add_argument("--workspace", action="store_true", help="select multiple windows for one spoken or typed goal")
    parser.add_argument("--speak", action="store_true", help="speak verified results in window or workspace mode")
    parser.add_argument("task", nargs="*")
    args = parser.parse_args()
    load_environment()
    if args.speak and not (args.window or args.workspace):
        parser.error("--speak requires --window or --workspace.")
    if args.workspace:
        if args.task:
            parser.error("Enter the goal after selecting the workspace windows.")
        from .workspace_session import run_workspace_session
        run_workspace_session(speak=args.speak)
        return
    if args.window:
        if args.task:
            parser.error("Enter the task after selecting a window.")
        from .window_session import run_window_session
        run_window_session(speak=args.speak)
        return
    if args.voice:
        if args.task:
            parser.error("--voice takes no typed task.")
        from .session import run_session
        run_session()
        return
    task = " ".join(args.task).strip()
    if not task or task.startswith("--") or len(task.encode("utf-16-le")) > 16000:
        parser.error("Supply a task of up to 8000 UTF-16 code units.")
    if args.desktop:
        from .session import run_session
        run_session(task)
        return
    provider, raw = generate(task)
    text = note_text(json.loads(raw))
    print(f"Preview ({provider})\n\n{text}\n")
    if args.save and input("Save this note? [y/N] ").strip().lower() == "y":
        print("Saved", save_note(text))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, RuntimeError, OSError, subprocess.SubprocessError, EOFError) as error:
        sys.exit(str(error) or "Input ended.")
