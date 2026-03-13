#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
from pathlib import Path


AUTH_PATH = Path.home() / ".codex" / "auth.json"


def main() -> int:
    if not AUTH_PATH.exists():
        print(f"missing auth file: {AUTH_PATH}", file=sys.stderr)
        return 1

    payload = json.loads(AUTH_PATH.read_text(encoding="utf-8"))
    token = ((payload.get("tokens") or {}).get("access_token") or "").strip()
    if not token:
        print("missing tokens.access_token in auth file", file=sys.stderr)
        return 1

    print(token)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
