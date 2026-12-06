"""
nba.py — descriptivos de la NBA para Kuota (sin modelo, sin probabilidades): promedios, últimos N partidos de
cada equipo por métrica, cara a cara y tabla. Lee datos/nba.csv (lo genera nba_datos.py). La API lo sirve en /nba.

Las líneas (para el X/N) no se calculan aquí: la web cuenta en cuántos de los últimos N partidos se pasó la
línea que elija el usuario, con la lista de partidos que devuelve vista_partido. La línea de arranque es la
media de la liga redondeada a ,5.
"""

import os

import pandas as pd

RUTA = "datos/nba.csv"
METRICAS = {"puntos": "Puntos", "puntos_1t": "Puntos 1ª mitad", "puntos_1c": "Puntos 1er cuarto",
            "triples": "Triples", "rebotes": "Rebotes", "asistencias": "Asistencias"}
LOGO_LIGA = "https://a.espncdn.com/i/teamlogos/leagues/500/nba.png"


def cargar(ruta: str = None) -> pd.DataFrame:
    df = pd.read_csv(ruta or RUTA, dtype={"match_id": str})
    return df.sort_values(["fecha_dt", "hora_local_txt", "match_id"]).reset_index(drop=True)


def disponible(ruta: str = None) -> bool:
    return os.path.exists(ruta or RUTA)


def temporada_actual(df) -> str:
    return df.temporada_txt.iloc[-1]


def equipos(df) -> list:
    t = df[df.temporada_txt == temporada_actual(df)]
    return sorted(set(t.equipo_local_txt) | set(t.equipo_visitante_txt))


def logos(df) -> dict:
    """{equipo: url del logo} con el último logo visto de cada equipo."""
    out = {}
    for lado in ("local", "visitante"):
        for eq, url in zip(df[f"equipo_{lado}_txt"], df[f"logo_{lado}_txt"]):
            if isinstance(url, str) and url:
                out[eq] = url
    return out


def _r(x, d=1):
    return None if x is None or pd.isna(x) else round(float(x), d)


def _linea(x):
    """Media -> línea típica de casa: el ,5 más cercano (226.3 -> 226.5; 11.9 -> 11.5)."""
    return None if x is None or pd.isna(x) else int(x) + 0.5


def partidos_equipo(df, equipo: str) -> pd.DataFrame:
    """Un renglón por partido del equipo, desde su punto de vista: favor, contra y total de cada métrica."""
    filas = []
    for lado, otro, cond in (("local", "visitante", "C"), ("visitante", "local", "F")):
        p = df[df[f"equipo_{lado}_txt"] == equipo]
        x = pd.DataFrame({"match_id": p.match_id, "fecha": p.fecha_dt, "hora": p.hora_local_txt,
                          "temporada": p.temporada_txt, "fase": p.fase_txt,
                          "rival": p[f"equipo_{otro}_txt"], "cond": cond, "prorroga": p.prorroga_flag})
        for m in METRICAS:
            x[f"{m}_favor"] = p[f"{m}_{lado}_val"]
            x[f"{m}_contra"] = p[f"{m}_{otro}_val"]
            x[f"{m}_total"] = p[f"{m}_{lado}_val"] + p[f"{m}_{otro}_val"]
        filas.append(x)
    out = pd.concat(filas).sort_values(["fecha", "hora", "match_id"])
    out["gano"] = out.puntos_favor > out.puntos_contra
    return out.reset_index(drop=True)


def _resumen(p: pd.DataFrame) -> dict:
    g = int(p.gano.sum())
    return {"J": len(p), "G": g, "P": len(p) - g}


def vista_liga(df) -> dict:
    """Resumen de la temporada actual: medias por métrica y tabla (récord, puntos a favor y en contra, forma)."""
    temp = temporada_actual(df)
    t = df[df.temporada_txt == temp]
    medias = []
    for m, nombre in METRICAS.items():
        tot = t[f"{m}_local_val"] + t[f"{m}_visitante_val"]
        medias.append({"metrica": m, "nombre": nombre, "total": _r(tot.mean()), "local": _r(t[f"{m}_local_val"].mean()),
                       "visitante": _r(t[f"{m}_visitante_val"].mean()), "linea": _linea(tot.mean()),
                       "pct_over": _r((tot > _linea(tot.mean())).mean(), 3)})
    tabla = []
    for eq in equipos(df):
        p = partidos_equipo(t, eq)
        if p.empty:
            continue
        casa, fuera = p[p.cond == "C"], p[p.cond == "F"]
        tabla.append({"equipo": eq, **_resumen(p), "pct": _r(p.gano.mean(), 3),
                      "casa": f"{int(casa.gano.sum())}-{len(casa) - int(casa.gano.sum())}",
                      "fuera": f"{int(fuera.gano.sum())}-{len(fuera) - int(fuera.gano.sum())}",
                      "PF": _r(p.puntos_favor.mean()), "PC": _r(p.puntos_contra.mean()),
                      "dif": _r(p.puntos_favor.mean() - p.puntos_contra.mean()),
                      "forma": ["G" if x else "P" for x in p.gano.tail(5)]})
    tabla.sort(key=lambda f: (-f["pct"], -f["dif"]))
    return {"temporada": temp, "partidos": len(t), "ultimo": df.fecha_dt.iloc[-1], "equipos": equipos(df),
            "medias": medias, "tabla": tabla, "logo": LOGO_LIGA, "logos": logos(df)}


def _equipo(df, equipo: str, cond: str, n: int, solo_cond: bool) -> dict:
    todos = partidos_equipo(df, equipo)
    temp = todos[todos.temporada == temporada_actual(df)]
    base = todos[todos.cond == cond] if solo_cond else todos
    ult = base.tail(n).iloc[::-1]                      # más reciente primero
    metricas = {}
    for m in METRICAS:
        t = temp[temp.cond == cond] if solo_cond else temp
        metricas[m] = {
            "temporada": {k: _r(t[f"{m}_{k}"].mean()) for k in ("favor", "contra", "total")},
            "ultimos": {k: _r(ult[f"{m}_{k}"].mean()) for k in ("favor", "contra", "total")},
            "partidos": [{"fecha": r.fecha, "rival": r.rival, "cond": r.cond, "favor": _r(r[f"{m}_favor"], 0),
                          "contra": _r(r[f"{m}_contra"], 0), "total": _r(r[f"{m}_total"], 0), "gano": bool(r.gano),
                          "prorroga": bool(r.prorroga)} for _, r in ult.iterrows()],
        }
    casa, fuera = temp[temp.cond == "C"], temp[temp.cond == "F"]
    return {"nombre": equipo, "record": _resumen(temp), "casa": _resumen(casa), "fuera": _resumen(fuera),
            "forma": ["G" if x else "P" for x in todos.gano.tail(5)], "metricas": metricas}


def vista_partido(df, local: str, visitante: str, n: int = 10, filtro: str = "Todos") -> dict:
    """Todo lo de un cruce en un solo paquete (las 6 métricas): promedios de temporada y de los últimos n,
    los últimos n partidos de cada equipo, medias de liga y el cara a cara (temporada actual y anterior).
    filtro = "Casa / fuera": el local solo con sus partidos en casa y el visitante solo fuera."""
    lista = equipos(df)
    if local not in lista or visitante not in lista or local == visitante:
        raise ValueError("equipos inválidos")
    if not 1 <= n <= 82 or filtro not in ("Todos", "Casa / fuera"):
        raise ValueError("n o filtro inválidos")
    solo = filtro == "Casa / fuera"
    temp = temporada_actual(df)
    t = df[df.temporada_txt == temp]
    liga = {}
    for m in METRICAS:
        tot = t[f"{m}_local_val"] + t[f"{m}_visitante_val"]
        por_equipo = pd.concat([t[f"{m}_local_val"], t[f"{m}_visitante_val"]]).mean()
        liga[m] = {"total": _r(tot.mean()), "equipo": _r(por_equipo), "linea_total": _linea(tot.mean()),
                   "linea_equipo": _linea(por_equipo)}
    temporadas = sorted(df.temporada_txt.unique())[-2:]
    h2h = df[df.temporada_txt.isin(temporadas) & (((df.equipo_local_txt == local) & (df.equipo_visitante_txt == visitante))
                                                  | ((df.equipo_local_txt == visitante) & (df.equipo_visitante_txt == local)))]
    cara = [{"fecha": r.fecha_dt, "temporada": r.temporada_txt, "fase": r.fase_txt, "local": r.equipo_local_txt,
             "visitante": r.equipo_visitante_txt, "prorroga": bool(r.prorroga_flag),
             **{m: [_r(r[f"{m}_local_val"], 0), _r(r[f"{m}_visitante_val"], 0)] for m in METRICAS}}
            for _, r in h2h.iloc[::-1].iterrows()]
    gana_local = sum((c["local"] == local) == (c["puntos"][0] > c["puntos"][1]) for c in cara)
    return {"temporada": temp, "ultimo": df.fecha_dt.iloc[-1], "n": n, "filtro": filtro, "metricas": METRICAS,
            "liga": liga, "local": _equipo(df, local, "C", n, solo), "visitante": _equipo(df, visitante, "F", n, solo),
            "cara": {"partidos": cara, "local": gana_local, "visitante": len(cara) - gana_local},
            "logos": {e: u for e, u in logos(df).items() if e in (local, visitante)}}
