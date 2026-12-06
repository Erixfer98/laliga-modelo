"""NBA: descarga (con ESPN simulado), descriptivos y API. Sin red."""
import datetime as dt
import random

import pandas as pd
import pytest

import nba
import nba_datos

EQUIPOS = ["Boston Celtics", "Los Angeles Lakers", "Denver Nuggets", "Miami Heat"]


def evento(eid, fecha_utc, local, visitante, ql, qv, tipo=2, anio=2027, stats=True, completo=True):
    def comp(nombre, q, lado):
        c = {"homeAway": lado, "team": {"id": str(EQUIPOS.index(nombre) + 1) if nombre in EQUIPOS else "99", "displayName": nombre, "logo": f"https://logo/{nombre[:3]}.png"},
             "score": str(sum(q)), "linescores": [{"value": x} for x in q]}
        if stats:
            c["statistics"] = [{"name": "threePointFieldGoalsMade", "displayValue": "12"},
                               {"name": "rebounds", "displayValue": "44"}, {"name": "assists", "displayValue": "25"}]
        return c
    return {"id": eid, "date": fecha_utc, "season": {"year": anio, "type": tipo},
            "competitions": [{"status": {"type": {"completed": completo}},
                              "competitors": [comp(local, ql, "home"), comp(visitante, qv, "away")]}]}


def test_fila_lee_puntos_cuartos_y_stats():
    f = nba_datos.fila(evento("1", "2026-11-03T00:30Z", "Boston Celtics", "Miami Heat", [30, 25, 28, 27], [20, 30, 25, 30]))
    assert f["fecha_dt"] == "2026-11-02" and f["hora_local_txt"] == "19:30"      # hora de Nueva York
    assert f["temporada_txt"] == "2026-27" and f["fase_txt"] == "Regular"
    assert (f["puntos_local_val"], f["puntos_1t_local_val"], f["puntos_1c_local_val"]) == (110, 55, 30)
    assert (f["puntos_visitante_val"], f["triples_local_val"], f["rebotes_visitante_val"]) == (105, 12, 44)
    assert f["prorroga_flag"] == 0


def test_fila_prorroga_y_descartes():
    f = nba_datos.fila(evento("2", "2026-11-03T00:30Z", "Boston Celtics", "Miami Heat", [25] * 4 + [10], [25] * 4 + [8]))
    assert f["prorroga_flag"] == 1 and f["puntos_local_val"] == 110          # el total incluye la prórroga
    assert nba_datos.fila(evento("3", "2026-10-10T00:30Z", "A", "B", [1] * 4, [1] * 4, tipo=1)) is None   # pretemporada
    assert nba_datos.fila(evento("4", "2027-02-15T00:30Z", "Team LeBron", "Team Giannis", [1] * 4, [1] * 4, tipo=4)) is None
    assert nba_datos.fila(evento("7", "2026-02-15T00:30Z", "Team Stars", "World", [10] * 4, [9] * 4)) is None   # All-Star como "Regular"
    assert nba_datos.fila(evento("5", "2026-11-03T00:30Z", "A", "B", [1] * 4, [1] * 4, completo=False)) is None


def test_fila_usa_el_summary_si_faltan_stats(monkeypatch):
    box = {"boxscore": {"teams": [
        {"team": {"id": "1"}, "statistics": [{"name": "threePointFieldGoalsMade-threePointFieldGoalsAttempted", "displayValue": "15-40"},
                                               {"name": "totalRebounds", "displayValue": "50"}, {"name": "assists", "displayValue": "30"}]},
        {"team": {"id": "4"}, "statistics": [{"name": "threePointFieldGoalsMade-threePointFieldGoalsAttempted", "displayValue": "9-30"},
                                               {"name": "totalRebounds", "displayValue": "40"}, {"name": "assists", "displayValue": "20"}]}]}}
    monkeypatch.setattr(nba_datos, "get", lambda url, **p: box)
    f = nba_datos.fila(evento("6", "2026-11-03T00:30Z", "Boston Celtics", "Miami Heat", [25] * 4, [24] * 4, stats=False))
    assert (f["triples_local_val"], f["rebotes_local_val"], f["asistencias_visitante_val"]) == (15, 50, 20)


def scoreboard_falso(dias):
    """{fecha 'AAAAMMDD': [eventos]} -> función get() de mentira."""
    def get(url, **p):
        return {"events": dias.get(p.get("dates"), [])}
    return get


def test_actualizar_incremental_sin_duplicados(tmp_path, monkeypatch):
    ruta = tmp_path / "nba.csv"
    dias = {"20261102": [evento("10", "2026-11-03T00:30Z", "Boston Celtics", "Miami Heat", [30] * 4, [25] * 4)]}
    monkeypatch.setattr(nba_datos, "get", scoreboard_falso(dias))
    monkeypatch.setattr(nba_datos, "INICIO", dt.date(2026, 11, 1))
    nba_datos.actualizar(salida=str(ruta), hoy=dt.date(2026, 11, 3))
    dias["20261103"] = [evento("11", "2026-11-04T00:00Z", "Miami Heat", "Boston Celtics", [20] * 4, [22] * 4)]
    df = nba_datos.actualizar(salida=str(ruta), hoy=dt.date(2026, 11, 4))
    assert list(df.match_id) == ["10", "11"] and list(df.columns) == nba_datos.COLUMNAS
    assert pd.read_csv(ruta).shape == (2, len(nba_datos.COLUMNAS))


def csv_sintetico(tmp_path):
    rnd = random.Random(1)
    filas, eid = [], 0
    for temp, inicio in (("2025-26", dt.date(2025, 10, 22)), ("2026-27", dt.date(2026, 10, 21))):
        for d in range(30):
            for i in range(0, 4, 2):
                l, v = (EQUIPOS[i], EQUIPOS[i + 1]) if d % 2 else (EQUIPOS[(i + 1) % 4], EQUIPOS[(i + 2) % 4])
                eid += 1
                f = {"match_id": str(eid), "fecha_dt": (inicio + dt.timedelta(days=d)).isoformat(), "hora_local_txt": "19:30",
                     "temporada_txt": temp, "fase_txt": "Regular", "equipo_local_txt": l, "equipo_visitante_txt": v,
                     "prorroga_flag": 0, "logo_local_txt": f"https://logo/{l[:3]}.png", "logo_visitante_txt": f"https://logo/{v[:3]}.png"}
                for lado in ("local", "visitante"):
                    q = [rnd.randint(22, 32) for _ in range(4)]
                    if lado == "visitante" and sum(q) == f["puntos_local_val"]:
                        q[3] += 1                                      # en la NBA no hay empates
                    f |= {f"puntos_{lado}_val": sum(q), f"puntos_1t_{lado}_val": q[0] + q[1], f"puntos_1c_{lado}_val": q[0],
                          f"triples_{lado}_val": rnd.randint(8, 18), f"rebotes_{lado}_val": rnd.randint(35, 52),
                          f"asistencias_{lado}_val": rnd.randint(18, 32)}
                filas.append(f)
    ruta = tmp_path / "nba.csv"
    pd.DataFrame(filas)[nba_datos.COLUMNAS].to_csv(ruta, index=False)
    return ruta


def test_vista_partido(tmp_path):
    df = nba.cargar(csv_sintetico(tmp_path))
    v = nba.vista_partido(df, "Boston Celtics", "Miami Heat", n=5)
    assert v["temporada"] == "2026-27" and set(v["liga"]) == set(nba.METRICAS)
    pts = v["local"]["metricas"]["puntos"]
    assert len(pts["partidos"]) == 5 and pts["partidos"][0]["fecha"] >= pts["partidos"][-1]["fecha"]   # reciente primero
    assert all(p["total"] == p["favor"] + p["contra"] for p in pts["partidos"])
    assert pts["ultimos"]["total"] == round(sum(p["total"] for p in pts["partidos"]) / 5, 1)
    assert v["liga"]["puntos"]["linea_total"] % 1 == 0.5
    r = v["local"]["record"]; assert r["J"] == r["G"] + r["P"] == r["J"]
    for c in v["cara"]["partidos"]:
        assert {c["local"], c["visitante"]} == {"Boston Celtics", "Miami Heat"}
    assert v["cara"]["local"] + v["cara"]["visitante"] == len(v["cara"]["partidos"])
    casa = nba.vista_partido(df, "Boston Celtics", "Miami Heat", n=5, filtro="Casa / fuera")
    assert all(p["cond"] == "C" for p in casa["local"]["metricas"]["puntos"]["partidos"])
    assert all(p["cond"] == "F" for p in casa["visitante"]["metricas"]["puntos"]["partidos"])
    with pytest.raises(ValueError):
        nba.vista_partido(df, "Boston Celtics", "Boston Celtics")


def test_vista_liga(tmp_path):
    v = nba.vista_liga(nba.cargar(csv_sintetico(tmp_path)))
    assert v["temporada"] == "2026-27" and len(v["tabla"]) == 4 and len(v["medias"]) == 6
    assert sum(f["G"] for f in v["tabla"]) == sum(f["P"] for f in v["tabla"]) == v["partidos"]
    assert [f["pct"] for f in v["tabla"]] == sorted((f["pct"] for f in v["tabla"]), reverse=True)


def test_api_nba(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    import api
    monkeypatch.setattr(nba, "RUTA", str(csv_sintetico(tmp_path)))
    api._nba.clear()
    c = TestClient(api.app)
    assert c.get("/nba").json()["temporada"] == "2026-27"
    r = c.get("/nba/partido", params={"local": "Boston Celtics", "visitante": "Miami Heat", "n": 10})
    assert r.status_code == 200 and len(r.json()["local"]["metricas"]["rebotes"]["partidos"]) == 10
    assert c.get("/nba/partido", params={"local": "X", "visitante": "Miami Heat"}).status_code == 404
    assert c.get("/logos").json()["equipos"]["nba"]["Miami Heat"] == "https://logo/Mia.png"
    assert "nba" not in c.get("/ligas").json()
