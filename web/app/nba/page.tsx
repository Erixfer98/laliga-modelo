"use client";
// NBA: solo descriptivos (sin modelo ni probabilidades). Equipos y métrica arriba; después promedios,
// en cuántos de los últimos N partidos se pasó la línea (la eliges tú), partido a partido, cara a cara y tabla.
// Todo sale de /nba y /nba/partido (nba.py). La selección se guarda aparte del fútbol (kuota-nba).
import { useEffect, useState } from "react";
import { Crest } from "@/components/Crest";
import { Card, ErrorBox } from "@/components/ui";
import { fechaCorta, num } from "@/lib/fmt";
import { useApi } from "@/lib/useApi";

type Prom = { favor: number | null; contra: number | null; total: number | null };
type Juego = { fecha: string; rival: string; cond: "C" | "F"; favor: number | null; contra: number | null; total: number | null; gano: boolean; prorroga: boolean };
type Rec = { J: number; G: number; P: number };
type Equipo = { nombre: string; record: Rec; casa: Rec; fuera: Rec; forma: string[]; metricas: Record<string, { temporada: Prom; ultimos: Prom; partidos: Juego[] }> };
type VistaNba = {
  temporada: string;
  ultimo: string;
  n: number;
  metricas: Record<string, string>;
  liga: Record<string, { total: number | null; equipo: number | null; linea_total: number | null; linea_equipo: number | null }>;
  local: Equipo;
  visitante: Equipo;
  cara: { partidos: CaraP[]; local: number; visitante: number };
};
// Cada métrica viene como [local, visitante] con su nombre como clave (puntos, triples, …).
type CaraP = { fecha: string; fase: string; local: string; visitante: string; prorroga: boolean; [met: string]: unknown };
type Par = [number | null, number | null];
type FilaTabla = { equipo: string; J: number; G: number; P: number; pct: number; casa: string; fuera: string; PF: number; PC: number; dif: number; forma: string[] };
type VistaLiga = { temporada: string; partidos: number; ultimo: string; equipos: string[]; tabla: FilaTabla[] };

const METRICAS: Record<string, string> = { puntos: "Puntos", puntos_1t: "1ª mitad", puntos_1c: "1er cuarto", triples: "Triples", rebotes: "Rebotes", asistencias: "Asistencias" };
const NS = [5, 10, 15, 20];
const FILTROS = ["Todos", "Casa / fuera"] as const;
type Sel = { local: string; visitante: string; met: string; n: number; filtro: (typeof FILTROS)[number] };
const INICIAL: Sel = { local: "", visitante: "", met: "puntos", n: 10, filtro: "Todos" };
const CLAVE = "kuota-nba";

/** "Los Angeles Lakers" -> "Lakers", "Portland Trail Blazers" -> "Blazers". */
const apodo = (s: string) => s.split(" ").slice(-1)[0];

export default function NBA() {
  const [sel, setSelRaw] = useState<Sel>(INICIAL);
  useEffect(() => {
    try {
      const g = JSON.parse(localStorage.getItem(CLAVE) ?? "null");
      if (g && typeof g === "object") setSelRaw((s) => ({ ...s, ...g, met: g.met in METRICAS ? g.met : s.met }));
    } catch {}
  }, []);
  const setSel = (cambio: Partial<Sel>) =>
    setSelRaw((s) => {
      const nuevo = { ...s, ...cambio };
      try { localStorage.setItem(CLAVE, JSON.stringify(nuevo)); } catch {}
      return nuevo;
    });

  const liga = useApi<VistaLiga>("/nba", {}, { cache: true });
  const equipos = liga.data?.equipos ?? [];
  const local = equipos.includes(sel.local) ? sel.local : (equipos[0] ?? "");
  const visitante = equipos.includes(sel.visitante) && sel.visitante !== local ? sel.visitante : (equipos.find((e) => e !== local) ?? "");
  const p = useApi<VistaNba>(local && visitante ? "/nba/partido" : null, { local, visitante, n: sel.n, filtro: sel.filtro }, { cache: true });
  const d = p.data;

  return (
    <div className="max-w-2xl mx-auto space-y-3">
      <div className="flex items-baseline gap-2">
        <h1 className="page-title">NBA</h1>
        <span className="text-xs text-mut">
          {liga.data ? `Temporada ${liga.data.temporada} · datos al ${fechaCorta(liga.data.ultimo)}` : ""}
        </span>
      </div>
      <p className="text-xs text-mut -mt-2">Solo estadística descriptiva: sin modelo ni probabilidades.</p>

      {liga.error ? (
        <ErrorBox error={liga.error} reintentar={liga.reintentar} />
      ) : (
        <section aria-label="Elegir enfrentamiento" className="rounded-card bg-card border border-line2 p-4 grid grid-cols-[1fr_28px_1fr] gap-2 items-start">
          {[
            { nombre: local, label: "Local", opciones: equipos, cambio: (e: string) => setSel({ local: e, visitante: e === visitante ? "" : visitante }), lado: "l" as const },
            { nombre: visitante, label: "Visitante", opciones: equipos.filter((e) => e !== local), cambio: (e: string) => setSel({ local, visitante: e }), lado: "v" as const },
          ].map((t, i) => (
            <div key={t.label} className={i ? "col-start-3 row-start-1 min-w-0" : "min-w-0"}>
              <div className="flex flex-col items-center gap-2 text-center">
                <Crest liga="nba" equipo={t.nombre} size={56} lado={t.lado} />
                <div className="eyebrow">{t.label}</div>
                <div className="text-sm font-extrabold leading-snug min-h-10">{t.nombre || "…"}</div>
              </div>
              <select aria-label={`Equipo ${t.label.toLowerCase()}`} className="ctl text-sm! mt-2" value={t.nombre} disabled={!equipos.length} onChange={(e) => t.cambio(e.target.value)}>
                {t.opciones.map((e) => <option key={e} value={e}>{e}</option>)}
              </select>
              {d && (
                <div className="text-[11px] text-mut text-center mt-2">
                  {(i ? d.visitante : d.local).record.G}-{(i ? d.visitante : d.local).record.P} · {i ? "fuera" : "casa"}{" "}
                  {(i ? d.visitante.fuera : d.local.casa).G}-{(i ? d.visitante.fuera : d.local.casa).P}
                  <Forma f={(i ? d.visitante : d.local).forma} />
                </div>
              )}
            </div>
          ))}
          <div className="col-start-2 row-start-1 text-mut text-xs font-bold pt-6 text-center">VS</div>
        </section>
      )}

      <div role="group" aria-label="Métrica" className="scrollx flex lg:flex-wrap gap-1.5 -mx-4 px-4 lg:mx-0 lg:px-0 pb-1">
        {Object.entries(METRICAS).map(([m, nombre]) => (
          <button key={m} type="button" aria-pressed={m === sel.met} onClick={() => setSel({ met: m })}
            className={`shrink-0 min-h-10 px-3.5 rounded-full text-sm font-bold border ${m === sel.met ? "primary border-transparent" : "bg-card border-line2 text-mut"}`}>
            {nombre}
          </button>
        ))}
      </div>
      <div className="flex items-center gap-2">
        <span className="text-xs text-mut font-semibold">Últimos</span>
        <Segmento label="Partidos recientes" opciones={NS.map((x) => ({ v: x, t: String(x) }))} valor={sel.n} onChange={(n) => setSel({ n })} />
        <span className="flex-1" />
        <Segmento label="Condición" opciones={FILTROS.map((f) => ({ v: f, t: f }))} valor={sel.filtro} onChange={(filtro) => setSel({ filtro })} />
      </div>

      {p.error && !d ? (
        <ErrorBox error={p.error} reintentar={p.reintentar} />
      ) : !d ? (
        <div role="status" className="space-y-3">
          <div className="h-40 rounded-card bg-card2 animate-pulse" />
          <div className="h-56 rounded-card bg-card2 animate-pulse" />
          <p className="text-xs text-mut text-center">Cargando…</p>
        </div>
      ) : (
        <div className={p.loading ? "opacity-60 transition-opacity" : ""} aria-busy={p.loading}>
          <Promedios d={d} met={sel.met} />
          <Lineas key={`${local}|${visitante}|${sel.met}`} d={d} met={sel.met} />
          <PartidoAPartido d={d} met={sel.met} />
          <CaraACara d={d} met={sel.met} />
        </div>
      )}

      {liga.data && <Tabla t={liga.data} />}
    </div>
  );
}

function Forma({ f }: { f: string[] }) {
  return (
    <span className="inline-flex gap-0.5 ml-1.5 align-middle" aria-label={`Últimos 5: ${f.join(" ")}`}>
      {f.map((x, i) => <span key={i} className={`w-1.5 h-1.5 rounded-full ${x === "G" ? "bg-ok" : "bg-bad"}`} />)}
    </span>
  );
}

function Promedios({ d, met }: { d: VistaNba; met: string }) {
  const filas = [
    { nombre: d.local.nombre, lado: "l" as const, m: d.local.metricas[met] },
    { nombre: d.visitante.nombre, lado: "v" as const, m: d.visitante.metricas[met] },
  ];
  const l = d.liga[met];
  const G = "grid grid-cols-[minmax(0,1fr)_3.6rem_3.6rem_3.6rem] gap-1 items-center";
  return (
    <Card titulo={`Promedios · ${METRICAS[met]}`} desc={`Por partido. Arriba los últimos ${d.n}, abajo la temporada ${d.temporada}. Total = las dos cifras sumadas (lo que se apuesta en el total del partido).${met === "puntos" ? " Los puntos incluyen la prórroga." : ""}`}>
      <div className={`${G} text-[11px] text-mut pb-1 border-b border-line2`}>
        <span />
        <span className="text-right">A favor</span>
        <span className="text-right">En contra</span>
        <span className="text-right">Total</span>
      </div>
      {filas.map((f) => (
        <div key={f.nombre} className="py-2 border-b border-line2">
          <div className={`${G} text-sm`}>
            <span className="flex items-center gap-2 min-w-0 font-bold">
              <Crest liga="nba" equipo={f.nombre} size={22} lado={f.lado} />
              <span className="truncate">{apodo(f.nombre)}</span>
            </span>
            <span className="text-right font-extrabold">{num(f.m.ultimos.favor, 1)}</span>
            <span className="text-right font-extrabold">{num(f.m.ultimos.contra, 1)}</span>
            <span className="text-right font-extrabold">{num(f.m.ultimos.total, 1)}</span>
          </div>
          <div className={`${G} text-xs text-mut`}>
            <span className="pl-[30px]">Temporada</span>
            <span className="text-right">{num(f.m.temporada.favor, 1)}</span>
            <span className="text-right">{num(f.m.temporada.contra, 1)}</span>
            <span className="text-right">{num(f.m.temporada.total, 1)}</span>
          </div>
        </div>
      ))}
      <div className={`${G} text-xs text-mut pt-2`}>
        <span>Media de la liga</span>
        <span className="text-right">{num(l.equipo, 1)}</span>
        <span className="text-right">{num(l.equipo, 1)}</span>
        <span className="text-right">{num(l.total, 1)}</span>
      </div>
    </Card>
  );
}

function Lineas({ d, met }: { d: VistaNba; met: string }) {
  const l = d.liga[met];
  const [total, setTotal] = useState(l.linea_total ?? 0);
  const [eqL, setEqL] = useState(l.linea_equipo ?? 0);
  const [eqV, setEqV] = useState(l.linea_equipo ?? 0);
  const paso = met.startsWith("puntos") ? (met === "puntos" ? 5 : 2) : 1;
  const sobre = (js: Juego[], k: "total" | "favor", x: number) => {
    const v = js.filter((j) => j[k] !== null);
    return { x: v.filter((j) => (j[k] as number) > x).length, n: v.length };
  };
  const pl = d.local.metricas[met].partidos;
  const pv = d.visitante.metricas[met].partidos;
  const filas = [
    { titulo: "Total partido", linea: total, set: setTotal, l: sobre(pl, "total", total), v: sobre(pv, "total", total) },
    { titulo: apodo(d.local.nombre), linea: eqL, set: setEqL, l: sobre(pl, "favor", eqL), v: null },
    { titulo: apodo(d.visitante.nombre), linea: eqV, set: setEqV, l: null, v: sobre(pv, "favor", eqV) },
  ];
  const G = "grid grid-cols-[minmax(0,1fr)_7.2rem_3rem_3rem] gap-1.5 items-center";
  return (
    <Card titulo="¿Se pasó la línea?" desc={`En cuántos de sus últimos ${d.n} partidos hubo más que la línea. Total partido = suma de los dos equipos; con el nombre de un equipo = solo lo suyo. La línea arranca en la media de la liga; muévela con − y + o escríbela. Verde = 80 % o más, rojo = 20 % o menos.`}>
      <div className={`${G} text-[11px] text-mut pb-1 border-b border-line2`}>
        <span>Mercado</span>
        <span className="text-center">Más de</span>
        <span className="flex justify-end"><Crest liga="nba" equipo={d.local.nombre} size={18} lado="l" /></span>
        <span className="flex justify-end"><Crest liga="nba" equipo={d.visitante.nombre} size={18} lado="v" /></span>
      </div>
      {filas.map((f) => (
        <div key={f.titulo} className={`${G} min-h-12 border-b border-line2 last:border-0 text-sm`}>
          <span className="font-semibold leading-tight">{f.titulo}</span>
          <span className="flex items-center justify-center gap-1">
            <button type="button" aria-label="Bajar línea" className="w-8 h-8 rounded-md bg-card2 font-bold" onClick={() => f.set(f.linea - paso)}>−</button>
            <input aria-label={`Línea ${f.titulo}`} inputMode="decimal" className="w-14 text-center bg-transparent font-extrabold" value={f.linea}
              onChange={(e) => { const x = Number(e.target.value.replace(",", ".")); if (Number.isFinite(x)) f.set(x); }} />
            <button type="button" aria-label="Subir línea" className="w-8 h-8 rounded-md bg-card2 font-bold" onClick={() => f.set(f.linea + paso)}>+</button>
          </span>
          <span className="text-right"><Cumple c={f.l} /></span>
          <span className="text-right"><Cumple c={f.v} /></span>
        </div>
      ))}
    </Card>
  );
}

function Cumple({ c }: { c: { x: number; n: number } | null }) {
  if (!c) return <span className="text-mut2">·</span>;
  const r = c.n ? c.x / c.n : 0;
  const cls = !c.n ? "text-mut2" : r >= 0.8 ? "text-ok font-extrabold" : r <= 0.2 ? "text-bad" : "font-semibold";
  return <span className={cls}>{c.n ? `${c.x}/${c.n}` : "—"}</span>;
}

function PartidoAPartido({ d, met }: { d: VistaNba; met: string }) {
  const [lado, setLado] = useState<"l" | "v">("l");
  const e = lado === "l" ? d.local : d.visitante;
  const js = e.metricas[met].partidos;
  return (
    <Card titulo={`Partido a partido · ${METRICAS[met]}`} desc="Más reciente arriba. vs = en casa, @ = fuera. G/P = ganó o perdió el partido; OT = hubo prórroga."
      right={<Segmento label="Equipo" opciones={[{ v: "l" as const, t: apodo(d.local.nombre) }, { v: "v" as const, t: apodo(d.visitante.nombre) }]} valor={lado} onChange={setLado} />}>
      <div className="grid grid-cols-[3.8rem_minmax(0,1fr)_4.6rem_3rem] gap-1.5 text-[11px] text-mut pb-1 border-b border-line2">
        <span>Fecha</span><span>Rival</span><span className="text-right">Favor–contra</span><span className="text-right">Total</span>
      </div>
      <ul>
        {js.map((j) => (
          <li key={j.fecha + j.rival} className="grid grid-cols-[3.8rem_minmax(0,1fr)_4.6rem_3rem] gap-1.5 items-center min-h-10 border-b border-line2 last:border-0 text-sm">
            <span className="text-xs text-mut">{fechaCorta(j.fecha)}</span>
            <span className="flex items-center gap-1.5 min-w-0">
              <span className={`text-[10px] font-extrabold w-4 ${j.gano ? "text-ok" : "text-bad"}`}>{j.gano ? "G" : "P"}</span>
              <span className="text-mut text-xs">{j.cond === "C" ? "vs" : "@"}</span>
              <Crest liga="nba" equipo={j.rival} size={18} />
              <span className="truncate">{apodo(j.rival)}</span>
              {j.prorroga && <span className="text-[10px] text-mut">OT</span>}
            </span>
            <span className="text-right font-semibold">{j.favor ?? "–"}–{j.contra ?? "–"}</span>
            <span className="text-right font-extrabold">{j.total ?? "–"}</span>
          </li>
        ))}
      </ul>
    </Card>
  );
}

function CaraACara({ d, met }: { d: VistaNba; met: string }) {
  const c = d.cara;
  return (
    <Card titulo={`Cara a cara · ${METRICAS[met]}`} desc="Temporada actual y anterior, en cualquier cancha."
      right={c.partidos.length ? <span className="text-xs font-semibold text-mut">{apodo(d.local.nombre)} {c.local} – {c.visitante} {apodo(d.visitante.nombre)}</span> : null}>
      {!c.partidos.length ? (
        <p className="text-sm text-mut">No se enfrentaron en las últimas dos temporadas.</p>
      ) : (
        <ul>
          {c.partidos.map((x) => {
            const pts = x.puntos as Par;
            const v = x[met] as Par;
            return (
            <li key={x.fecha + x.local} className="grid grid-cols-[4.2rem_minmax(0,1fr)] gap-2 py-2 border-b border-line2 last:border-0 text-sm">
              <span className="text-xs text-mut pt-0.5">{fechaCorta(x.fecha)}</span>
              <span className="min-w-0">
                <span className="block truncate">
                  {apodo(x.local)} <b className="font-extrabold">{pts[0] ?? "–"} – {pts[1] ?? "–"}</b> {apodo(x.visitante)}
                  {x.prorroga && <span className="text-[10px] text-mut"> OT</span>}
                  {x.fase !== "Regular" && <span className="text-[10px] text-mut"> · {x.fase}</span>}
                </span>
                {met !== "puntos" && (
                  <span className="block text-xs text-mut">
                    {METRICAS[met]}: <b className="text-txt">{v[0] ?? "–"} – {v[1] ?? "–"}</b> · total {(v[0] ?? 0) + (v[1] ?? 0)}
                  </span>
                )}
              </span>
            </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}

function Tabla({ t }: { t: VistaLiga }) {
  const G = "grid grid-cols-[1.3rem_minmax(0,1fr)_3rem_2.8rem_2.8rem_2.9rem] gap-1 items-center";
  return (
    <details className="rounded-card bg-card border border-line2 p-4">
      <summary className="font-bold cursor-pointer min-h-11 flex items-center">Tabla {t.temporada} · {t.partidos} partidos</summary>
      <div className={`${G} text-[11px] text-mut pb-1 border-b border-line2 mt-2`}>
        <span>#</span><span>Equipo</span><span className="text-right">G-P</span>
        <span className="text-right">PF</span><span className="text-right">PC</span><span className="text-right">Dif</span>
      </div>
      {t.tabla.map((f, i) => (
        <div key={f.equipo} className={`${G} min-h-10 border-b border-line2 last:border-0 text-sm`}>
          <span className="text-xs text-mut">{i + 1}</span>
          <span className="flex items-center gap-1.5 min-w-0"><Crest liga="nba" equipo={f.equipo} size={18} /><span className="truncate">{apodo(f.equipo)}</span></span>
          <span className="text-right font-semibold">{f.G}-{f.P}</span>
          <span className="text-right">{num(f.PF, 1)}</span>
          <span className="text-right">{num(f.PC, 1)}</span>
          <span className={`text-right font-semibold ${f.dif > 0 ? "text-ok" : f.dif < 0 ? "text-bad" : ""}`}>{f.dif > 0 ? "+" : ""}{num(f.dif, 1)}</span>
        </div>
      ))}
      <p className="text-[11px] text-mut2 mt-2">PF / PC = puntos a favor / en contra por partido. Sin división por conferencia.</p>
    </details>
  );
}

function Segmento<T extends string | number>({ label, opciones, valor, onChange }: { label: string; opciones: { v: T; t: string }[]; valor: T; onChange: (v: T) => void }) {
  return (
    <div role="group" aria-label={label} className="flex p-0.5 rounded-lg bg-card2">
      {opciones.map((o) => (
        <button key={String(o.v)} type="button" aria-pressed={o.v === valor} onClick={() => onChange(o.v)}
          className={`min-h-9 px-2.5 rounded-md text-xs font-bold whitespace-nowrap ${o.v === valor ? "bg-card text-txt shadow-sm" : "text-mut"}`}>
          {o.t}
        </button>
      ))}
    </div>
  );
}
