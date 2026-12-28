#!/usr/bin/env python3
"""
Auto-renovador de tokens de larga duración (60 días) de Instagram Graph API.
Corre automáticamente en GitHub Actions cada 25 días (si configuras GH_SECRETS_PAT)
o manualmente en 3 segundos desde tu Mac con `gh`.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QUEUES_DIR = ROOT / "colas_nube"


def refresh_token(token: str) -> tuple[str, int]:
    q = urllib.parse.urlencode({"grant_type": "ig_refresh_token", "access_token": token})
    url = f"https://graph.instagram.com/refresh_access_token?{q}"
    with urllib.request.urlopen(url, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["access_token"], int(data.get("expires_in", 0))


def main() -> int:
    repo = os.environ.get("GITHUB_REPOSITORY", "jyfc101272-beep/fabrica-reels-nube")
    gh_pat = os.environ.get("GH_SECRETS_PAT", "").strip()

    prefixes = []
    for qf in sorted(QUEUES_DIR.glob("*.json")):
        d = json.loads(qf.read_text(encoding="utf-8"))
        px = d.get("secret_prefix", "").strip()
        if px and px not in prefixes:
            prefixes.append(px)

    env = os.environ.copy()
    if gh_pat:
        env["GH_TOKEN"] = gh_pat

    for px in prefixes:
        tok = os.environ.get(f"{px}_ACCESS_TOKEN", "").strip()
        if not tok:
            print(f"⏭️  {px}: sin token configurado.")
            continue
        try:
            new_tok, exp = refresh_token(tok)
            days = round(exp / 86400, 1)
            print(f"✓ {px}: token renovado por {days} días.")
            if gh_pat:
                subprocess.run(["gh", "secret", "set", f"{px}_ACCESS_TOKEN", "--repo", repo], input=new_tok, text=True, check=True, env=env)
                print(f"  ✓ Secret {px}_ACCESS_TOKEN actualizado automáticamente en {repo}.")
            else:
                print(f"  ℹ️ Define GH_SECRETS_PAT en GitHub Secrets para actualizar {px}_ACCESS_TOKEN automáticamente.")
        except Exception as exc:
            print(f"⚠️  {px}: no se pudo renovar ({exc})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
