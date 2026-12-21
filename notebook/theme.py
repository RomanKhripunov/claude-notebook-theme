"""Keep the light theme inside one session (standard library only).

Claude Code has no per-session theme: `/notebook` sets it and then this puts the old
value back into settings.json. The running session keeps the light one, others never see it.
"""
import json
import os
import re
import sys
from pathlib import Path


def restore(settings: Path, theme: str, shown: str = "light") -> bool:
    if not settings.exists():
        return False
    text = settings.read_text(encoding="utf-8")
    new, count = re.subn(r'("theme"\s*:\s*)"' + re.escape(shown) + '"', lambda m: m[1] + json.dumps(theme), text)
    if count:
        settings.write_text(new, encoding="utf-8")
    return bool(count)


if __name__ == "__main__":
    config = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    restore(config / "settings.json", *sys.argv[1:3])
