"""Costa Rica: ESPN no siempre publica tiros, corners, faltas ni tarjetas. Lo que falta queda vacio, nunca en 0,
y la app solo muestra y modela las metricas con datos."""
import pandas as pd
import pytest
from fastapi.testclient import TestClient

import api
import espn
import kuota
import modelo as mo

SIN_DATOS = ("tiros", "tiros_a_puerta", "corners", "faltas", "amarillas", "rojas")


def _summary(monkeypatch, s):
    monkeypatch.setattr(espn, "get", lambda *a, **k: s)
    return lambda goles: espn.descanso_y_tarjetas("crc.1", "1", "10", "20", goles)


def _gol(tid, per):
    return {"type": {"text": "Goal"}, "team": {"id": tid}, "period": {"number": per}, "scoringPlay": True}


def test_partido_sin_cobertura_queda_vacio(monkeypatch):
    r = _summary(monkeypatch, {})(3)
    assert set(r.values()) == {None}


def test_descanso_por_eventos_solo_si_estan_todos_los_goles(monkeypatch):
    f = _summary(monkeypatch, {"keyEvents": [_gol("10", 1), _gol("20", 2)]})
    assert (f(2)["ht_l"], f(2)["ht_v"]) == (1, 0)
    assert f(3)["ht_l"] is None
    assert f(2)["yc_l"] is None          # goles publicados, tarjetas no


def test_con_cobertura_el_cero_es_cero(monkeypatch):
    s = {"header": {"competitions": [{"competitors": [{"team": {"id": t}, "linescores": [{"value": 0}]} for t in ("10", "20")]}]},
         "boxscore": {"teams": [{"team": {"id": t}, "statistics": [{"name": "yellowCards", "displayValue": "0"}]} for t in ("10", "20")]}}
    assert set(_summary(monkeypatch, s)(1).values()) == {0}


@pytest.mark.parametrize("tiros", [None, "0"])
def test_estadisticas_en_cero_o_ausentes_quedan_vacias(monkeypatch, tiros):
    import datetime as dt
    st = [] if tiros is None else [{"name": k, "displayValue": tiros} for k in espn.STATS]
    eq = lambda lado, i, g: {"homeAway": lado, "score": g, "team": {"id": i, "displayName": f"Equipo {i}"}, "statistics": st}
    sb = {"events": [{"id": "1", "date": "2026-08-02T02:00Z", "status": {"type": {"completed": True}, "period": 2},
                      "competitions": [{"competitors": [eq("home", "10", "2"), eq("away", "20", "1")]}]}]}
    monkeypatch.setattr(espn, "get", lambda url, **k: sb if url.endswith("scoreboard") else {})
    (f,) = espn.partidos_dia("crc.1", dt.date(2026, 8, 2), {}, "America/Costa_Rica", espn.temporada)
    assert (f["Date"], f["Time"], f["temporada_txt"], f["FTHG"], f["FTAG"]) == ("01/08/2026", "20:00", "Apertura 2026", 2, 1)
    assert all(f[f"{c}_{lado}"] is None for c in espn.STATS.values() for lado in "lv")


def test_las_ligas_actuales_conservan_sus_9_metricas():
    for liga in kuota.ligas_disponibles():
        if liga != "costarica":
            assert kuota.metricas_con_datos(kuota.cargar(liga)) == list(mo.METRICAS), liga


@pytest.mark.parametrize("vacias", [SIN_DATOS, ()])     # aunque ESPN traiga corners, Costa Rica muestra solo goles
def test_api_con_liga_que_solo_tiene_goles(tmp_path, monkeypatch, vacias):
    d = pd.read_csv("datos/bbdd_ligamx.csv")
    for m in vacias:
        d[list(mo.METRICAS[m][:2])] = None
    d.to_csv(tmp_path / "bbdd_costarica.csv", index=False)
    monkeypatch.setattr(kuota, "CARPETA_DATOS", str(tmp_path))
    api._cache.pop("costarica", None)
    c = TestClient(api.app)
    v = c.get("/liga/costarica").json()          # tendencias por defecto = corners, que aqui no hay
    assert [m["metrica"] for m in v["medias"]] == ["goles", "goles_1t", "goles_2t"]
    assert v["tendencias"]["metrica"] == "goles" and v["tendencias"]["filas"]
    q = {"local": v["equipos"][0], "visitante": v["equipos"][1], "modo": "compacto"}
    r = c.get("/liga/costarica/partido", params={**q, "met": "goles"})
    assert r.status_code == 200 and r.json()["mercados"][0]["ventaja"] == "sin probar"
    r = c.get("/liga/costarica/partido", params={**q, "met": "corners"})
    assert r.status_code == 422 and "sin datos de corners" in r.json()["detail"]
    api._cache.pop("costarica", None)


def test_partido_de_escritorio_no_cuenta():
    import generar_bbdd as g
    c = pd.DataFrame({"Date": ["26/07/2026", "02/08/2026"], "HomeTeam": ["AD San Carlos", "Saprissa"]})
    assert g.quitar_no_jugados(c, g.LIGAS["costarica"]["no_jugados"]).HomeTeam.tolist() == ["Saprissa"]
    d = kuota.cargar("costarica")
    assert not ((d.fecha_dt == "26/07/2026") & (d.equipo_local_txt == "AD San Carlos")).any()
