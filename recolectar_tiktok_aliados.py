#!/usr/bin/env python3
import datetime as dt
import json
import re
import subprocess
import sys
import time
from pathlib import Path
from zoneinfo import ZoneInfo

ALIADOS = [
    "radio.pana", "radioaventurav", "eltrovapd", "un2devainas", "elcuartoroj0",
    "rikibunker", "misioncultura_ve", "candelaria.canta", "analisisgeo_politico",
    "vozproletaria24", "juanchomartorano_43", "misionculturaaragua_ve",
    "valerio.pedalea.y", "majezene", "natural.estereo90.1fm", "nolbe61",
    "carlospachecoisava", "radial.apc..gmvm.paraiso", "atodacapacidad",
    "lailatajeldine", "merlinguell", "yosoymichellenadine", "tybuvzla",
    "siembra90.7fm", "billybatt65_rcm89.5fm", "cinematecanacional_ve",
    "suareznayfer", "lascocuizas92.1fm",
]

SALIDA_JSON = Path("playlist.json")
MAX_VIDEOS = 20
VENTANA_DIAS = 7
TZ_CARACAS = ZoneInfo("America/Caracas")


def extraer_id(entrada: dict) -> str:
    vid = str(entrada.get("id") or "").strip()
    if vid.isdigit():
        return vid
    url = str(entrada.get("webpage_url") or entrada.get("url") or "")
    m = re.search(r"/video/(\d+)", url)
    return m.group(1) if m else ""


def estado_fecha(entrada: dict, limite_dt: dt.datetime) -> str:
    ts = entrada.get("timestamp")
    if isinstance(ts, (int, float)) and ts > 0:
        fecha = dt.datetime.fromtimestamp(ts, tz=TZ_CARACAS)
        return "reciente" if fecha >= limite_dt else "antiguo"
    upload_date = str(entrada.get("upload_date") or "").strip()
    if re.fullmatch(r"\d{8}", upload_date):
        fecha = dt.datetime.strptime(upload_date, "%Y%m%d").replace(tzinfo=TZ_CARACAS)
        return "reciente" if fecha >= limite_dt else "antiguo"
    return "sin_fecha"


def consultar_perfil_ytdlp(usuario: str) -> tuple[list[dict], str]:
    url = f"https://www.tiktok.com/@{usuario}"
    cmd = [
        "yt-dlp",
        "--dump-single-json",
        "--flat-playlist",
        "--no-warnings",
        "--playlist-end", "5",
        url,
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=20, check=False)
    except FileNotFoundError:
        return [], "yt-dlp no instalado"
    except subprocess.TimeoutExpired:
        return [], "timeout"

    if proc.returncode != 0 or not proc.stdout.strip():
        err = (proc.stderr or "").strip().splitlines()
        motivo = err[-1][:120] if err else f"exit={proc.returncode}"
        return [], motivo

    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return [], "json_invalido"

    entries = data.get("entries")
    if not isinstance(entries, list) or not entries:
        return [], "sin_entradas"
    return entries, "ok"


def main() -> int:
    previo = {}
    if SALIDA_JSON.exists():
        try:
            previo = json.loads(SALIDA_JSON.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            previo = {}

    ahora = dt.datetime.now(TZ_CARACAS)
    limite = ahora - dt.timedelta(days=VENTANA_DIAS)

    ids_semana = []
    ids_sin_fecha = []
    fallidos = []

    usuarios = list(dict.fromkeys(ALIADOS))
    for idx, usuario in enumerate(usuarios):
        entradas, estado = consultar_perfil_ytdlp(usuario)
        elegido_reciente = ""
        elegido_sin_fecha = ""

        for item in entradas:
            if not isinstance(item, dict):
                continue
            vid = extraer_id(item)
            if not vid:
                continue
            marca = estado_fecha(item, limite)
            if marca == "reciente" and not elegido_reciente:
                elegido_reciente = vid
                break
            if marca == "sin_fecha" and not elegido_sin_fecha:
                elegido_sin_fecha = vid

        if elegido_reciente:
            if elegido_reciente not in ids_semana:
                ids_semana.append(elegido_reciente)
            print(f"[OK] {usuario} -> {elegido_reciente} (reciente)")
        elif elegido_sin_fecha:
            if elegido_sin_fecha not in ids_sin_fecha:
                ids_sin_fecha.append(elegido_sin_fecha)
            print(f"[SIN_FECHA] {usuario} -> {elegido_sin_fecha}")
        else:
            fallidos.append(usuario)
            print(f"[FALLO] {usuario} -> {estado}")

        if idx < len(usuarios) - 1:
            time.sleep(1.0)

    combinados = list(ids_semana)
    for vid in ids_sin_fecha:
        if len(combinados) >= MAX_VIDEOS:
            break
        if vid not in combinados:
            combinados.append(vid)

    ids_previos = [
        str(x).strip()
        for x in (previo.get("tiktokVideos") or [])
        if str(x).strip().isdigit()
    ]
    for vid in ids_previos:
        if len(combinados) >= MAX_VIDEOS:
            break
        if vid not in combinados:
            combinados.append(vid)

    final_ids = combinados[:MAX_VIDEOS]
    cambio_ids = final_ids != ids_previos

    payload = {
        "playlistSemanalID": previo.get("playlistSemanalID", "PLRZynffBs6Hg"),
        "tiktokVideos": final_ids,
        "actualizadoEnCaracas": ahora.isoformat() if cambio_ids else previo.get("actualizadoEnCaracas", ahora.isoformat()),
        "perfilesSinRecoleccion": fallidos,
    }
    SALIDA_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"Guardados {len(final_ids)} IDs "
        f"(nuevos_semana={len(ids_semana)}, sin_fecha={len(ids_sin_fecha)}, "
        f"cambio_ids={cambio_ids}). Sin recolección: {len(fallidos)}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
