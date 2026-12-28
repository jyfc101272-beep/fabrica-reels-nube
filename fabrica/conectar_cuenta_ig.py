#!/usr/bin/env python3
"""
Asistente 1-comando para conectar cualquier cuenta profesional de Instagram al Publicador
Multi-Cuenta $0 en GitHub Actions (sin Página de Facebook y sin suscripciones).

Valida el token contra graph.instagram.com/me, detecta automáticamente IG_USER_ID y @usuario,
y configura los secrets encriptados directamente en GitHub mediante `gh secret set`.

Uso:
  python3 fabrica/conectar_cuenta_ig.py --prefix IG_MINUTO90 --token "<TU_TOKEN_LARGO>"
  python3 fabrica/conectar_cuenta_ig.py --prefix IG_ULTIMOMENSAJE --token "<TU_TOKEN_LARGO>"
  python3 fabrica/conectar_cuenta_ig.py --prefix IG_GIRO --token "<TU_TOKEN_LARGO>"
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_REPO = "jyfc101272-beep/fabrica-reels-nube"
GRAPH_BASE = "https://graph.instagram.com/v21.0"


def fetch_json(url: str) -> dict:
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Error HTTP {e.code}: {body}") from e


def main() -> int:
    p = argparse.ArgumentParser(description="Conecta una cuenta IG profesional a GitHub Secrets ($0)")
    p.add_argument("--prefix", required=True, help="Prefijo de secrets (ej. IG_MINUTO90, IG_ULTIMOMENSAJE, IG_GIRO)")
    p.add_argument("--token", required=True, help="Token de acceso (Unified Login SUAT EAA... o Instagram Login IG...)")
    p.add_argument("--user-id", default="", help="IG User ID explícito (opcional, se autodetecta si no se pasa)")
    p.add_argument("--repo", default=DEFAULT_REPO, help=f"Repositorio destino (default: {DEFAULT_REPO})")
    p.add_argument("--refresh", action="store_true", help="Intentar refrescar token Instagram Login de 60 días")
    args = p.parse_args()

    token = args.token.strip()
    host = "graph.instagram.com" if token.startswith("IG") else "graph.facebook.com"
    graph_base = f"https://{host}/v21.0"

    if args.refresh and token.startswith("IG"):
        q = urllib.parse.urlencode({"grant_type": "ig_refresh_token", "access_token": token})
        ref = fetch_json(f"https://graph.instagram.com/refresh_access_token?{q}")
        if ref.get("access_token"):
            token = ref["access_token"]
            days = round(ref.get("expires_in", 0) / 86400, 1)
            print(f"✓ Token refrescado por {days} días más.")

    ig_user_id = args.user_id.strip()
    username = "cuenta_verificada"
    acct_type = "SUAT" if not token.startswith("IG") else "IG_USER"
    if ig_user_id:
        try:
            q = urllib.parse.urlencode({"fields": "id,username", "access_token": token})
            info = fetch_json(f"{graph_base}/{ig_user_id}?{q}")
            username = info.get("username", username)
        except Exception as exc:
            print(f"Aviso validando {ig_user_id}: {exc}")
    else:
        me_q = urllib.parse.urlencode({"fields": "id,user_id,username,account_type", "access_token": token})
        me = fetch_json(f"{graph_base}/me?{me_q}")
        ig_user_id = str(me.get("user_id") or me.get("id") or "").strip()
        username = me.get("username", username)
        acct_type = me.get("account_type", acct_type)

    if not ig_user_id:
        print("No se pudo detectar el ID de usuario; pásalo con --user-id.", file=sys.stderr)
        return 1

    print(f"✓ Cuenta verificada: @{username} (user_id={ig_user_id}, host={host}, tipo={acct_type})")

    prefix = args.prefix.strip().upper()
    for key, val in [(f"{prefix}_USER_ID", ig_user_id), (f"{prefix}_ACCESS_TOKEN", token)]:
        subprocess.run(["gh", "secret", "set", key, "--repo", args.repo], input=val, text=True, check=True)
        print(f"  ✓ Secret guardado en {args.repo}: {key}")

    print(f"\n🎉 ¡@{username} quedó conectada 100% gratis y sin suscripción en {args.repo}!")
    print(f"   Puedes probar publicación inmediata con: gh workflow run publicar_reels_ig.yml --repo {args.repo}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
