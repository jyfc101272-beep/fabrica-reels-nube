#!/usr/bin/env python3
"""
Publicador Multi-Cuenta 100% Gratuito en la Nube (GitHub Actions) para Instagram Reels.
Usa la API oficial de Instagram con Instagram Login (graph.instagram.com) — SIN Página de Facebook
y SIN suscripciones (Metricool/Buffer), con soporte para cuentas ilimitadas en `colas_nube/*.json`.

Variables de entorno por cuenta (GitHub Secrets), según `secret_prefix` en cada JSON:
  - <PREFIX>_USER_ID       (ej. IG_MINUTO90_USER_ID)
  - <PREFIX>_ACCESS_TOKEN  (ej. IG_MINUTO90_ACCESS_TOKEN)
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

API_VERSION = os.environ.get("IG_API_VERSION", "v21.0")
TZ = ZoneInfo("America/Mexico_City")
ROOT = Path(__file__).resolve().parent.parent
QUEUES_DIR = ROOT / "colas_nube"


def graph_base_for_token(token: str) -> str:
    # Unified Login SUAT tokens start with "EAA" -> graph.facebook.com; legacy Instagram tokens ("IG...") -> graph.instagram.com
    host = "graph.instagram.com" if token.startswith("IG") else "graph.facebook.com"
    return f"https://{host}/{API_VERSION}"


def api_request(method: str, url: str, params: dict | None = None) -> dict:
    data = None
    if params:
        encoded = urllib.parse.urlencode(params)
        if method.upper() == "GET":
            sep = "&" if "?" in url else "?"
            url = f"{url}{sep}{encoded}"
        else:
            data = encoded.encode("utf-8")

    req = urllib.request.Request(url, data=data, method=method.upper())
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {e.code} en {url.split('?')[0]}: {body}") from e


def publish_reel(ig_user_id: str, token: str, item: dict) -> str:
    graph_base = graph_base_for_token(token)
    video_url = item["video_url"]
    caption = item.get("caption", "")
    cover_url = item.get("cover_url")

    create_params = {
        "media_type": "REELS",
        "video_url": video_url,
        "caption": caption,
        "share_to_feed": "true",
        "access_token": token,
    }
    if cover_url:
        create_params["cover_url"] = cover_url

    print(f"  [1/3] Creando contenedor Reels para {item['id']} ({graph_base})...")
    created = api_request("POST", f"{graph_base}/{ig_user_id}/media", create_params)
    creation_id = created["id"]
    print(f"        creation_id={creation_id}")

    print("  [2/3] Esperando procesamiento en servidores de Meta...")
    for attempt in range(1, 40):
        status = api_request(
            "GET",
            f"{graph_base}/{creation_id}",
            {"fields": "status_code,status", "access_token": token},
        )
        code = status.get("status_code", "")
        print(f"        intento {attempt:02d}: status_code={code}")
        if code == "FINISHED":
            break
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Error procesando Reel {item['id']}: {status}")
        time.sleep(5)
    else:
        raise RuntimeError(f"Timeout esperando procesamiento de {item['id']}")

    print("  [3/3] Publicando Reel en Instagram...")
    published = api_request(
        "POST",
        f"{graph_base}/{ig_user_id}/media_publish",
        {"creation_id": creation_id, "access_token": token},
    )
    media_id = published["id"]

    permalink = ""
    try:
        info = api_request("GET", f"{graph_base}/{media_id}", {"fields": "permalink", "access_token": token})
        permalink = info.get("permalink", "")
    except Exception as exc:
        print(f"        Aviso: no se pudo leer permalink: {exc}")

    first_comment = (item.get("first_comment") or "").strip()
    if first_comment:
        try:
            api_request("POST", f"{graph_base}/{media_id}/comments", {"message": first_comment, "access_token": token})
            print("        Primer comentario publicado.")
        except Exception as exc:
            print(f"        Aviso: no se pudo publicar primer comentario: {exc}")

    return permalink or f"media_id:{media_id}"


def process_queue_file(qpath: Path, now: datetime) -> tuple[bool, bool]:
    """Retorna (hubo_cambio, hubo_error)."""
    data = json.loads(qpath.read_text(encoding="utf-8"))
    account = data.get("account", qpath.stem)
    prefix = data.get("secret_prefix", "IG").strip()

    ig_user_id = os.environ.get(f"{prefix}_USER_ID", "").strip()
    token = os.environ.get(f"{prefix}_ACCESS_TOKEN", "").strip()

    if not ig_user_id or not token:
        print(f"⏭️  {account} ({qpath.name}): faltan secrets {prefix}_USER_ID / {prefix}_ACCESS_TOKEN — omitida.")
        return False, False

    target = None
    for item in data.get("items", []):
        if item.get("status") != "pending":
            continue
        if not item.get("video_url"):
            continue
        not_before = datetime.fromisoformat(item["not_before"])
        if not_before <= now:
            target = item
            break

    if not target:
        pending_count = sum(1 for x in data.get("items", []) if x.get("status") == "pending")
        print(f"✓  {account}: sin Reels vencidos en esta hora ({pending_count} programados a futuro).")
        return False, False

    print(f"🚀 {account}: publicando {target['id']} (programado {target['not_before']})")
    try:
        url = publish_reel(ig_user_id, token, target)
        target["status"] = "published"
        target["published_at"] = datetime.now(TZ).isoformat(timespec="seconds")
        target["published_url"] = url
        target.pop("last_error", None)
        qpath.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"✅ {account}: publicado con éxito -> {url}")
        return True, False
    except Exception as exc:
        target["last_error"] = str(exc)
        target["last_error_at"] = datetime.now(TZ).isoformat(timespec="seconds")
        qpath.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"❌ {account}: ERROR publicando {target['id']}: {exc}", file=sys.stderr)
        return True, True


def main() -> int:
    now = datetime.now(TZ)
    print(f"=== Publicador Multi-Cuenta IG (Hora CDMX: {now.isoformat(timespec='seconds')}) ===")
    if not QUEUES_DIR.exists():
        print("No existe carpeta colas_nube/; nada que procesar.")
        return 0

    qfiles = sorted(QUEUES_DIR.glob("*.json"))
    if not qfiles:
        print("No hay archivos JSON en colas_nube/.")
        return 0

    any_error = False
    for qf in qfiles:
        _, err = process_queue_file(qf, now)
        if err:
            any_error = True

    return 1 if any_error else 0


if __name__ == "__main__":
    raise SystemExit(main())
