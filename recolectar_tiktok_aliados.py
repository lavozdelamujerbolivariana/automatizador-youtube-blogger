#!/usr/bin/env python3
import datetime as dt
import json
import re
import subprocess
import sys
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


def dentro_de_semana(entrada: dict, limite_dt: dt.datetime) -> bool:
    ts = entrada.get("timestamp")
    if isinstance(ts, (int, float)) and ts > 0:
        fecha = dt.datetime.fromtimestamp(ts, tz=TZ_CARACAS)
        return fecha >= limite_dt
    upload_date = str(entrada.get("upload_date") or "").strip()
    if re.fullmatch(r"\d{8}", upload_date):
        fecha = dt.datetime.strptime(upload_date, "%Y%m%d").replace(tzinfo=TZ_CARACAS)
        return fecha >= limite_dt
    return False


def consultar_perfil_ytdlp(usuario: str) -> list[dict]:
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
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=35, check=False)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return []
    if proc.returncode != 0 or not proc.stdout.strip():
        return []
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return []
    entries = data.get("entries")
    return entries if isinstance(entries, list) else []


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
    fallidos = []

    for usuario in dict.fromkeys(ALIADOS):
        entradas = consultar_perfil_ytdlp(usuario)
        elegido = ""
        for item in entradas:
            if not isinstance(item, dict):
                continue
            if dentro_de_semana(item, limite):
                vid = extraer_id(item)
                if vid:
                    elegido = vid
                    break
        if elegido and elegido not in ids_semana:
            ids_semana.append(elegido)
        else:
            fallidos.append(usuario)

    # Respaldo: si hubo bloqueos, conserva IDs previos válidos sin superar MAX_VIDEOS
    ids_previos = [
        str(x).strip()
        for x in (previo.get("tiktokVideos") or [])
        if str(x).strip().isdigit()
    ]
    for vid in ids_previos:
        if len(ids_semana) >= MAX_VIDEOS:
            break
        if vid not in ids_semana:
            ids_semana.append(vid)

    payload = {
        "playlistSemanalID": previo.get("playlistSemanalID", "PLRZynffBs6Hg"),
        "tiktokVideos": ids_semana[:MAX_VIDEOS],
        "actualizadoEnCaracas": ahora.isoformat(),
        "perfilesSinRecoleccion": fallidos,
    }
    SALIDA_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Guardados {len(payload['tiktokVideos'])} IDs. Sin recolección: {len(fallidos)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
