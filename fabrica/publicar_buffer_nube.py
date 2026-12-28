#!/usr/bin/env python3
"""
Publicador / Auto-Rellenador Automático Multi-Cuenta 100% Gratuito ($0 para siempre)
usando Buffer Free Personal API (`https://uploads.buffer.com` + `https://api.buffer.com`)
y GitHub Actions 24/7 (incluso con tu Mac apagada).

Cómo funciona:
  1. Consulta tu organización y todos los canales conectados en Buffer automáticamente.
  2. Para cada cola en `colas_nube/<cuenta>.json` cuyo canal esté conectado en Buffer:
     - Cuenta cuántos posts están actualmente en `status: scheduled` en ese canal (límite Free: 10).
     - Calcula `espacios_libres = max(0, max_queue - programados_actuales)`.
     - Toma los siguientes Reels `pending`, sube cada MP4 directamente desde GitHub Releases
       vía `POST https://uploads.buffer.com/uploads/url` (sin descargar el video), espera el `assetId`,
       y llama a `createPost` (GraphQL) con `type: reel`, `shouldShareToFeed: true`, `firstComment`,
       `thumbnailOffset` y `dueAt` exacto en UTC.
     - Marca cada item como `status: "scheduled_buffer_api"` con su `buffer_post_id` para nunca duplicar.
  3. Cada hora GitHub Actions revisa: apenas sale un Reel en Instagram y baja la cola de 10 a 9,
     mete automáticamente el siguiente Reel pendiente. ¡En la práctica, cola ilimitada a $0 siempre!
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("America/Mexico_City")
ROOT = Path(__file__).resolve().parent.parent
QUEUES_DIR = ROOT / "colas_nube"
BUFFER_GQL = "https://api.buffer.com"
BUFFER_UPLOAD_URL = "https://uploads.buffer.com/uploads/url"


def http_json(url: str, token: str, payload: dict | None = None, method: str = "POST", extra_headers: list[str] | None = None) -> tuple[int, dict]:
    cmd = [
        "curl", "-sS", "-w", "\n%{http_code}",
        "-X", method, url,
        "-H", f"Authorization: Bearer {token}",
        "-H", "Accept: application/json",
    ]
    if payload is not None:
        cmd += ["-H", "Content-Type: application/json", "-d", json.dumps(payload)]
    for h in (extra_headers or []):
        cmd += ["-H", h]
    out = subprocess.check_output(cmd, text=True)
    body_str, code_str = out.rsplit("\n", 1)
    code = int(code_str.strip())
    try:
        data = json.loads(body_str) if body_str.strip() else {}
    except Exception:
        data = {"raw": body_str[:600]}
    return code, data


def gql(token: str, query: str, variables: dict | None = None) -> dict:
    code, data = http_json(BUFFER_GQL, token, {"query": query, "variables": variables or {}})
    if code >= 400 or data.get("errors"):
        raise RuntimeError(f"Buffer GraphQL error (HTTP {code}): {json.dumps(data, ensure_ascii=False)[:600]}")
    return data["data"]


def get_org_and_channels(token: str) -> tuple[str, dict[str, dict]]:
    acc = gql(token, "query { account { id organizations { id name } } }")
    orgs = acc["account"]["organizations"]
    if not orgs:
        raise RuntimeError("No se encontró organización en Buffer.")
    org_id = orgs[0]["id"]
    ch_res = gql(
        token,
        """
        query($orgId: OrganizationId!) {
          channels(input: { organizationId: $orgId }) {
            id
            name
            displayName
            service
            isDisconnected
          }
        }
        """,
        {"orgId": org_id},
    )
    by_name: dict[str, dict] = {}
    for ch in ch_res["channels"]:
        if ch.get("isDisconnected"):
            continue
        key = (ch.get("name") or "").lstrip("@").lower()
        if ch.get("service") == "instagram" and key:
            by_name[key] = ch
    return org_id, by_name


def count_scheduled_posts(token: str, org_id: str, channel_id: str) -> list[dict]:
    res = gql(
        token,
        """
        query($orgId: OrganizationId!, $chIds: [ChannelId!]!) {
          posts(input: { organizationId: $orgId, filter: { channelIds: $chIds, status: [scheduled] } }) {
            edges {
              node { id dueAt status text }
            }
          }
        }
        """,
        {"orgId": org_id, "chIds": [channel_id]},
    )
    return [e["node"] for e in res["posts"]["edges"]]


def upload_video_from_url(token: str, org_id: str, video_url: str) -> str:
    filename = video_url.rsplit("/", 1)[-1]
    print(f"    [1/2] Subiendo a Buffer desde URL: {filename} ...", flush=True)
    code, data = http_json(
        BUFFER_UPLOAD_URL,
        token,
        payload={
            "url": video_url,
            "metadata": {
                "filename": filename,
                "organizationId": org_id,
            },
        },
        extra_headers=["Prefer: wait=60"],
    )
    if code >= 400:
        raise RuntimeError(f"Error subiendo video URL (HTTP {code}): {json.dumps(data, ensure_ascii=False)[:500]}")

    asset_id = data.get("assetId") or data.get("id") or (data.get("asset") or {}).get("id")
    status_url = data.get("statusUrl") or data.get("pollUrl") or data.get("location")
    status = str(data.get("status") or "").lower()

    # Si Buffer devolvió 202 / pending y un pollUrl o uploadId, esperar hasta completar
    if not asset_id or status in ("pending", "processing", "queued"):
        upload_id = data.get("uploadId") or data.get("id")
        poll_url = status_url or (f"https://uploads.buffer.com/uploads/{upload_id}" if upload_id else None)
        if poll_url:
            for attempt in range(1, 36):
                time.sleep(3)
                pcode, pdata = http_json(poll_url, token, payload=None, method="GET")
                pstatus = str(pdata.get("status") or "").lower()
                asset_id = pdata.get("assetId") or (pdata.get("asset") or {}).get("id") or asset_id
                print(f"          poll {attempt:02d}: status={pstatus} assetId={asset_id}", flush=True)
                if pstatus in ("completed", "complete", "ready", "succeeded") and asset_id:
                    break
                if pstatus in ("failed", "error"):
                    raise RuntimeError(f"Fallo procesando upload en Buffer: {pdata}")
    if not asset_id:
        raise RuntimeError(f"Buffer no devolvió assetId tras subir {filename}: {json.dumps(data, ensure_ascii=False)[:500]}")

    # Esperar unos segundos a que el asset esté listo para createPost si acaba de subir
    print(f"          ✓ assetId={asset_id}", flush=True)
    return str(asset_id)


def edit_post_due_at(token: str, post_id: str, due_iso: str) -> dict:
    res = gql(
        token,
        """
        mutation EditScheduledPost($input: EditPostInput!) {
          editPost(input: $input) {
            ... on PostActionSuccess {
              post {
                id
                status
                dueAt
              }
            }
            ... on MutationError {
              message
            }
          }
        }
        """,
        {"input": {"id": post_id, "mode": "customScheduled", "dueAt": due_iso}},
    )
    ep = res["editPost"]
    if "message" in ep and "post" not in ep:
        raise RuntimeError(f"Buffer rechazó editPost: {ep['message']}")
    return ep["post"]


def delete_post_buffer(token: str, post_id: str) -> None:
    res = gql(
        token,
        """
        mutation DeletePost($input: DeletePostInput!) {
          deletePost(input: $input) {
            ... on DeletePostSuccess {
              id
            }
            ... on MutationError {
              message
            }
          }
        }
        """,
        {"input": {"id": post_id}},
    )
    dp = res["deletePost"]
    if "message" in dp and "id" not in dp:
        raise RuntimeError(f"Buffer rechazó deletePost: {dp['message']}")


def schedule_reel_buffer(token: str, channel_id: str, asset_id: str, item: dict) -> dict:
    # Calcular dueAt en UTC (si la hora ya pasó, programar +20 min desde ahora)
    now_utc = datetime.now(timezone.utc)
    dt = datetime.fromisoformat(item["not_before"]).astimezone(timezone.utc)
    if dt <= now_utc + timedelta(minutes=5):
        dt = now_utc + timedelta(minutes=20)
    due_iso = dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")

    # Thumbnail offset inteligente (ms): 12500ms en Quizzes (sin spoiler), 1400ms en VS/Fichajes/Chats
    item_id_low = item["id"].lower()
    thumb_ms = int(item.get("thumbnail_offset_ms") or (12500 if "quiz" in item_id_low else 1400))

    ig_meta: dict = {
        "type": "reel",
        "shouldShareToFeed": True,
    }
    if os.environ.get("BUFFER_PAID_FIRST_COMMENT", "").lower() in ("1", "true"):
        first_comment = (item.get("first_comment") or "").strip()
        if first_comment:
            ig_meta["firstComment"] = first_comment

    post_input = {
        "channelId": channel_id,
        "text": item["caption"],
        "schedulingType": "automatic",
        "mode": "customScheduled",
        "dueAt": due_iso,
        "needsApproval": False,
        "assets": [
            {
                "video": {
                    "id": asset_id,
                    "metadata": {
                        "thumbnailOffset": thumb_ms,
                    },
                }
            }
        ],
        "metadata": {
            "instagram": ig_meta,
        },
    }

    print(f"    [2/2] Programando Reel {item['id']} para {due_iso} ...", flush=True)
    res = gql(
        token,
        """
        mutation CreateReel($input: CreatePostInput!) {
          createPost(input: $input) {
            ... on PostActionSuccess {
              post {
                id
                status
                dueAt
              }
            }
            ... on MutationError {
              message
            }
          }
        }
        """,
        {"input": post_input},
    )
    cp = res["createPost"]
    if "message" in cp and "post" not in cp:
        raise RuntimeError(f"Buffer rechazó createPost: {cp['message']}")
    return cp["post"]


def main() -> int:
    parser = argparse.ArgumentParser(description="Auto-rellenador Buffer Free API multi-cuenta ($0)")
    parser.add_argument("--account", help="Procesar solo una cuenta (ej. minuto90off)")
    parser.add_argument("--max-queue", type=int, default=10, help="Tope de cola Buffer Free por canal (default 10)")
    parser.add_argument("--limit", type=int, default=10, help="Máximo de Reels nuevos a programar en esta corrida")
    args = parser.parse_args()

    token = os.environ.get("BUFFER_API_KEY", "").strip()
    if not token:
        print("⏭️  BUFFER_API_KEY no definido — omitiendo paso de Buffer.")
        return 0

    now = datetime.now(TZ)
    print(f"=== Auto-Publicador Buffer Free API (Hora CDMX: {now.isoformat(timespec='seconds')}) ===", flush=True)
    org_id, ig_channels = get_org_and_channels(token)
    print(f"Organización Buffer: {org_id} | Canales IG conectados: {list(ig_channels.keys())}", flush=True)

    qfiles = sorted(QUEUES_DIR.glob("*.json"))
    if args.account:
        qfiles = [QUEUES_DIR / f"{args.account}.json"]

    any_err = False
    for qf in qfiles:
        if not qf.exists():
            continue
        data = json.loads(qf.read_text(encoding="utf-8"))
        acct_key = data.get("account", qf.stem).lstrip("@").lower()
        ch = ig_channels.get(acct_key)
        if not ch:
            print(f"⏭️  @{acct_key}: no conectado en Buffer (se maneja por otra vía o falta conectar).", flush=True)
            continue

        scheduled = count_scheduled_posts(token, org_id, ch["id"])
        scheduled_by_id = {p["id"]: p for p in scheduled}
        free_slots = max(0, args.max_queue - len(scheduled))
        pending_items = [it for it in data.get("items", []) if it.get("status") == "pending" and it.get("video_url")]
        print(f"\n📲 @{acct_key} ({ch['id']}): {len(scheduled)}/{args.max_queue} en cola | {free_slots} libres | {len(pending_items)} pendientes", flush=True)

        changed = False

        # 1) Sincronizar horarios (reprogramar en Buffer si `not_before` cambió en la cola)
        now_utc = datetime.now(timezone.utc)
        for item in data.get("items", []):
            if item.get("status") != "scheduled_buffer_api":
                continue
            post_id = item.get("buffer_post_id")
            if not post_id or post_id not in scheduled_by_id:
                continue
            desired_dt = datetime.fromisoformat(item["not_before"]).astimezone(timezone.utc)
            if desired_dt <= now_utc + timedelta(minutes=5):
                desired_dt = now_utc + timedelta(minutes=15)
            desired_iso = desired_dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")
            current_due_str = scheduled_by_id[post_id].get("dueAt") or item.get("buffer_due_at") or ""
            try:
                current_dt = datetime.fromisoformat(current_due_str.replace("Z", "+00:00"))
                diff_sec = abs((desired_dt - current_dt).total_seconds())
            except Exception:
                diff_sec = 999999
            if diff_sec <= 120:
                continue

            print(f"    🕒 Reprogramando {item['id']} ({post_id}): {current_due_str} -> {desired_iso}", flush=True)
            try:
                post = edit_post_due_at(token, post_id, desired_iso)
                new_dt = datetime.fromisoformat(post["dueAt"].replace("Z", "+00:00"))
                if abs((desired_dt - new_dt).total_seconds()) > 120:
                    raise RuntimeError(f"editPost devolvió dueAt sin cambios ({post['dueAt']})")
                item["buffer_due_at"] = post["dueAt"]
                item["rescheduled_at_run"] = datetime.now(TZ).isoformat(timespec="seconds")
                item.pop("last_error", None)
                changed = True
                print(f"       ✅ Reprogramado vía editPost: dueAt={post['dueAt']}", flush=True)
            except Exception as edit_exc:
                print(f"       ⚠️ editPost no disponible ({edit_exc}); usando deletePost + createPost...", flush=True)
                try:
                    delete_post_buffer(token, post_id)
                    asset_id = item.get("buffer_asset_id") or upload_video_from_url(token, org_id, item["video_url"])
                    item["buffer_asset_id"] = asset_id
                    post = schedule_reel_buffer(token, ch["id"], asset_id, item)
                    item["buffer_post_id"] = post["id"]
                    item["buffer_due_at"] = post["dueAt"]
                    item["rescheduled_at_run"] = datetime.now(TZ).isoformat(timespec="seconds")
                    item.pop("last_error", None)
                    changed = True
                    print(f"       ✅ Reprogramado vía recreate: id={post['id']} dueAt={post['dueAt']}", flush=True)
                except Exception as rec_exc:
                    item["last_error"] = str(rec_exc)
                    changed = True
                    any_err = True
                    print(f"       ❌ Error reprogramando {item['id']}: {rec_exc}", file=sys.stderr, flush=True)

        # 2) Auto-rellenar espacios libres con items pendientes
        to_push = min(free_slots, len(pending_items), args.limit)
        for item in pending_items[:to_push]:
            try:
                asset_id = item.get("buffer_asset_id") or upload_video_from_url(token, org_id, item["video_url"])
                item["buffer_asset_id"] = asset_id
                post = schedule_reel_buffer(token, ch["id"], asset_id, item)
                item["status"] = "scheduled_buffer_api"
                item["buffer_post_id"] = post["id"]
                item["buffer_due_at"] = post["dueAt"]
                item["scheduled_at_run"] = datetime.now(TZ).isoformat(timespec="seconds")
                item.pop("last_error", None)
                changed = True
                print(f"    ✅ Programado en Buffer: id={post['id']} dueAt={post['dueAt']}", flush=True)
            except Exception as exc:
                item["last_error"] = str(exc)
                changed = True
                any_err = True
                print(f"    ❌ Error con {item['id']}: {exc}", file=sys.stderr, flush=True)
                # Si falla por límite de cola, parar esta cuenta
                if "limit" in str(exc).lower() or "queue" in str(exc).lower():
                    break

        if changed:
            qf.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return 1 if any_err else 0


if __name__ == "__main__":
    raise SystemExit(main())
