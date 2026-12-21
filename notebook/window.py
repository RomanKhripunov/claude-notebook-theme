"""Find the iTerm2 window that shows a background session (standard library only).

A background session has its own virtual terminal. The window the person looks at
belongs to another `claude` process; pick the one that was typed in last.
"""
from __future__ import annotations  # the system python3 on macOS may be 3.9

import json
import os
import re
import subprocess


def pick(processes: list, last_input) -> dict | None:
    """processes: (tty, "command ENV=...") pairs; last_input: tty -> time."""
    found = []
    for tty, line in processes:
        # A value may hold spaces ("Hotkey Window"): it ends where the next NAME= starts
        env = dict(re.findall(r"(?<!\S)([A-Za-z_]\w*)=(.*?)(?=\s+[A-Za-z_]\w*=|$)", line))
        program = os.path.basename(line.split(" ", 1)[0])
        if (tty != "??" and program == "claude" and "CLAUDE_JOB_DIR" not in env
                and env.get("TERM_PROGRAM") == "iTerm.app" and "ITERM_SESSION_ID" in env):
            found.append({"tty": tty, "id": env["ITERM_SESSION_ID"],
                          "profile": env.get("ITERM_PROFILE", "Default")})
    return max(found, key=lambda w: last_input(w["tty"]), default=None)


def processes() -> list:
    out = subprocess.run(["ps", "axeww", "-o", "tty=,command="], capture_output=True,
                         text=True, errors="replace", check=True).stdout
    return [tuple(line.split(None, 1)) for line in out.splitlines() if len(line.split(None, 1)) == 2]


if __name__ == "__main__":
    print(json.dumps(pick(processes(), lambda tty: os.stat(f"/dev/{tty}").st_atime)))
