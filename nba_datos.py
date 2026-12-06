"""
nba_datos.py — partidos de la NBA desde ESPN (scoreboard por día) -> datos/nba.csv.

Qué guarda por partido (local y visitante): puntos finales (con prórroga, como se apuestan), puntos de la
1ª mitad y del 1er cuarto, triples anotados, rebotes y asistencias. Más fecha y hora de Nueva York,
temporada ("2026-27"), fase (Regular / Play-in / Playoffs), si hubo prórroga y la URL del logo de cada equipo.

Temporadas: 2025-26 y 2026-27 (desde el 1/10/2025). Fuera pretemporada y Juego de Estrellas (ESPN lo marca a veces
como temporada regular: se filtra por id de equipo, las 30 franquicias tienen id 1-30).
Incremental: si datos/nba.csv existe, solo vuelve a pedir desde el último partido menos DIAS_REPASO días.
--completo lo rehace todo.

Uso: python nba_datos.py [--completo]
El archivo NO se llama bbdd_*.csv a propósito: validar_bbdd.py y el modelo de fútbol no deben leerlo.
"""

import datetime as dt
import os
import sys
import time
from zoneinfo import ZoneInfo

import pandas as pd
import requests

SB = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard"
SUM = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary"
SALIDA = "datos/nba.csv"
INICIO = dt.date(2025, 10, 1)
DIAS_REPASO = 3
PAUSA = 0.3
TZ = ZoneInfo("America/New_York")
FASES = {2: "Regular", 3: "Playoffs", 5: "Play-in"}           # 1 = pretemporada, 4 = Juego de Estrellas: fuera

# métrica -> (nombre en el scoreboard de ESPN, nombres posibles en el boxscore del summary)
STATS = {"triples": ("threePointFieldGoalsMade", ("threePointFieldGoalsMade-threePointFieldGoalsAttempted",)),
         "rebotes": ("rebounds", ("totalRebounds", "rebounds")),
         "asistencias": ("assists", ("assists",))}
METRICAS = ["puntos", "puntos_1t", "puntos_1c", *STATS]
COLUMNAS = (["match_id", "fecha_dt", "hora_local_txt", "temporada_txt", "fase_txt", "equipo_local_txt", "equipo_visitante_txt"]
            + [f"{m}_{lado}_val" for m in METRICAS for lado in ("local", "visitante")]
            + ["prorroga_flag", "logo_local_txt", "logo_visitante_txt"])


def get(url: str, **params) -> dict:
    r = requests.get(url, params=params, timeout=30)
    r.raise_for_status()
    time.sleep(PAUSA)
    return r.json()


def entero(x):
    """'12' -> 12; '12-35' -> 12 (hechos de hechos-intentos); vacío o raro -> None."""
    try:
        return int(float(str(x).split("-")[0]))
    except (TypeError, ValueError):
        return None


def stat_scoreboard(comp: dict, nombre: str):
    for s in comp.get("statistics", []):
        if s.get("name") == nombre:
            return entero(s.get("displayValue", s.get("value")))
    return None


def stats_summary(event_id: str) -> dict:
    """Respaldo: {team_id: {metrica: valor}} desde el boxscore del summary, si el scoreboard no trae alguna estadística."""
    s = get(SUM, event=event_id)
    out = {}
    for t in s.get("boxscore", {}).get("teams", []):
        vals = {}
        for m, (_, nombres) in STATS.items():
            for st in t.get("statistics", []):
                if st.get("name") in nombres:
                    vals[m] = entero(st.get("displayValue"))
                    break
        out[t.get("team", {}).get("id")] = vals
    return out


def temporada(anio_espn: int) -> str:
    """ESPN numera la temporada por el año en que termina: 2027 -> '2026-27'."""
    return f"{anio_espn - 1}-{str(anio_espn)[-2:]}"


def fila(ev: dict):
    """Un evento del scoreboard -> fila de datos/nba.csv, o None si no aplica (no terminado, pretemporada, All-Star)."""
    comp = ev.get("competitions", [{}])[0]
    if not comp.get("status", ev.get("status", {})).get("type", {}).get("completed"):
        return None
    fase = FASES.get(ev.get("season", {}).get("type"))
    equipos = {c.get("homeAway"): c for c in comp.get("competitors", [])}
    if fase is None or set(equipos) != {"home", "away"}:
        return None
    h, a = equipos["home"], equipos["away"]
    if not all(str(c.get("team", {}).get("id", "")).isdigit() and 1 <= int(c["team"]["id"]) <= 30 for c in (h, a)):
        return None                    # solo las 30 franquicias: fuera Juego de Estrellas (Team Stars, World…) y exhibiciones
    inicio = dt.datetime.fromisoformat(ev["date"].replace("Z", "+00:00")).astimezone(TZ)
    r = {"match_id": str(ev["id"]), "fecha_dt": inicio.date().isoformat(), "hora_local_txt": inicio.strftime("%H:%M"),
         "temporada_txt": temporada(ev["season"]["year"]), "fase_txt": fase,
         "equipo_local_txt": h["team"]["displayName"], "equipo_visitante_txt": a["team"]["displayName"],
         "logo_local_txt": h["team"].get("logo", ""), "logo_visitante_txt": a["team"].get("logo", "")}
    periodos = 0
    for lado, c in (("local", h), ("visitante", a)):
        q = [entero(x.get("value", x.get("displayValue"))) for x in c.get("linescores", [])]
        periodos = max(periodos, len(q))
        r[f"puntos_{lado}_val"] = entero(c.get("score"))
        r[f"puntos_1c_{lado}_val"] = q[0] if len(q) >= 1 else None
        r[f"puntos_1t_{lado}_val"] = q[0] + q[1] if len(q) >= 2 and None not in q[:2] else None
        for m, (nombre, _) in STATS.items():
            r[f"{m}_{lado}_val"] = stat_scoreboard(c, nombre)
    r["prorroga_flag"] = int(periodos > 4)
    if any(r[f"{m}_{lado}_val"] is None for m in STATS for lado in ("local", "visitante")):
        try:
            box = stats_summary(r["match_id"])
            for lado, c in (("local", h), ("visitante", a)):
                for m, v in box.get(c["team"]["id"], {}).items():
                    if r[f"{m}_{lado}_val"] is None:
                        r[f"{m}_{lado}_val"] = v
        except Exception as e:
            print("AVISO: summary sin respuesta", r["match_id"], e)
    return r


def descargar(desde: dt.date, hasta: dt.date) -> pd.DataFrame:
    filas, d = [], desde
    while d <= hasta:
        try:
            for ev in get(SB, dates=d.strftime("%Y%m%d"), limit=50).get("events", []):
                f = fila(ev)
                if f:
                    filas.append(f)
        except Exception as e:
            print("AVISO: día sin respuesta", d, e)
        d += dt.timedelta(days=1)
    return pd.DataFrame(filas, columns=COLUMNAS)


def actualizar(completo: bool = False, salida: str = SALIDA, hoy: dt.date = None) -> pd.DataFrame:
    hoy = hoy or dt.datetime.now(TZ).date()
    viejo = None if completo or not os.path.exists(salida) else pd.read_csv(salida, dtype={"match_id": str})
    desde = INICIO if viejo is None or viejo.empty else dt.date.fromisoformat(viejo.fecha_dt.max()) - dt.timedelta(days=DIAS_REPASO)
    nuevo = descargar(desde, hoy)
    df = nuevo if viejo is None else pd.concat([viejo, nuevo])
    df = df.drop_duplicates("match_id", keep="last").sort_values(["fecha_dt", "hora_local_txt", "match_id"])
    for c in COLUMNAS:
        if c.endswith("_val") or c.endswith("_flag"):
            df[c] = pd.to_numeric(df[c], errors="coerce").astype("Int64")
    df = df[COLUMNAS].reset_index(drop=True)
    n_eq = len(set(df.equipo_local_txt) | set(df.equipo_visitante_txt))
    if n_eq != 30:
        print(f"AVISO: {n_eq} equipos en datos/nba.csv (se esperaban 30)")
    malos = df[(df.puntos_local_val < df.puntos_1t_local_val) | (df.puntos_visitante_val < df.puntos_1t_visitante_val)]
    for _, m in malos.iterrows():
        print("AVISO: puntos finales menores que la 1ª mitad", m.match_id, m.equipo_local_txt, "vs", m.equipo_visitante_txt)
    vacias = int(df[[c for c in COLUMNAS if c.endswith("_val")]].isna().sum().sum())
    print(f"NBA: {len(df)} partidos ({len(nuevo)} pedidos desde {desde}), {df.equipo_local_txt.nunique()} equipos, {vacias} celdas vacías")
    if len(df):
        os.makedirs(os.path.dirname(salida), exist_ok=True)
        df.to_csv(salida, index=False)
    return df


if __name__ == "__main__":
    actualizar(completo="--completo" in sys.argv)
