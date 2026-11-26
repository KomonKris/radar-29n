"""Participación 29N por provincia: validar, mensaje de Telegram, documento y envío.

Mismo bot, mismos canales y misma función de envío que radar.py. La captura la hace
Claude en la rutina (lee la fuente y escribe corte.json); este script hace lo determinista:

  python participacion.py validar <corte.json>                sale 1 si no cuadra
  python participacion.py mensaje <corte.json>                HTML de Telegram (tabla en <pre>)
  python participacion.py informe <corte.json>...             HTML del documento (todos los cortes del día)
  python participacion.py enviar <destino> --texto F [--pdf F]  igual que radar.py enviar
  python participacion.py --self-check

corte.json:
  {"corte": "14:00" | "18:00" | "cierre", "hora_dato": "14:05", "fuente": "Ministerio del Interior",
   "escrutado": 98.2,            # solo en "cierre": % escrutado cuando se toma el dato
   "total": 37.1,                # participación nacional, %
   "provincias": {"Madrid": 38.4, ...}}   # las 52, con los nombres de PROVINCIAS
Comparación: data/participacion_23j.json, mismo esquema con un bloque por corte.
"""
import html
import json
import sys
from pathlib import Path

import radar  # tg_call, enviar, config: el bot y los canales son los del radar

ROOT = Path(__file__).resolve().parent
REF = ROOT / "data" / "participacion_23j.json"
CORTES = {"14:00": "Avance de las 14:00", "18:00": "Avance de las 18:00", "cierre": "Participación al cierre"}
PIE = "Dato oficial de participación; sin valoración."
# nombre canónico -> etiqueta corta para la tabla de Telegram (cabe en un móvil: ≤ 11 caracteres)
PROVINCIAS = {
    "Álava": "Álava", "Albacete": "Albacete", "Alicante": "Alicante", "Almería": "Almería",
    "Asturias": "Asturias", "Ávila": "Ávila", "Badajoz": "Badajoz", "Baleares": "Baleares",
    "Barcelona": "Barcelona", "Bizkaia": "Bizkaia", "Burgos": "Burgos", "Cáceres": "Cáceres",
    "Cádiz": "Cádiz", "Cantabria": "Cantabria", "Castellón": "Castellón", "Ceuta": "Ceuta",
    "Ciudad Real": "C. Real", "Córdoba": "Córdoba", "A Coruña": "A Coruña", "Cuenca": "Cuenca",
    "Gipuzkoa": "Gipuzkoa", "Girona": "Girona", "Granada": "Granada", "Guadalajara": "Guadalajara",
    "Huelva": "Huelva", "Huesca": "Huesca", "Jaén": "Jaén", "León": "León", "Lleida": "Lleida",
    "Lugo": "Lugo", "Madrid": "Madrid", "Málaga": "Málaga", "Melilla": "Melilla", "Murcia": "Murcia",
    "Navarra": "Navarra", "Ourense": "Ourense", "Palencia": "Palencia", "Las Palmas": "Las Palmas",
    "Pontevedra": "Pontevedra", "La Rioja": "La Rioja", "Salamanca": "Salamanca",
    "Santa Cruz de Tenerife": "S.C. Tfe.", "Segovia": "Segovia", "Sevilla": "Sevilla", "Soria": "Soria",
    "Tarragona": "Tarragona", "Teruel": "Teruel", "Toledo": "Toledo", "Valencia": "Valencia",
    "Valladolid": "Valladolid", "Zamora": "Zamora", "Zaragoza": "Zaragoza",
}


def errores(c):
    out = []
    if c.get("corte") not in CORTES:
        out.append(f"corte: {c.get('corte')!r} no es 14:00, 18:00 ni cierre")
    p = c.get("provincias") or {}
    if set(p) != set(PROVINCIAS):
        falta, sobra = set(PROVINCIAS) - set(p), set(p) - set(PROVINCIAS)
        out.append(f"provincias: faltan {sorted(falta)} · sobran {sorted(sobra)}")
    for k, v in [("total", c.get("total")), *p.items()]:
        if not isinstance(v, (int, float)) or not 0 < v <= 100:
            out.append(f"{k}: {v!r} no es un % válido")
    if c.get("corte") == "cierre" and not isinstance(c.get("escrutado"), (int, float)):
        out.append("escrutado: obligatorio en el cierre")
    if p and isinstance(c.get("total"), (int, float)) and not min(p.values()) <= c["total"] <= max(p.values()):
        out.append("total fuera del rango de las provincias")
    if radar.nombra(json.dumps(c, ensure_ascii=False)):
        out.append("menciona a un proveedor")
    return out


def ref(corte):
    return radar.cargar(REF).get(corte) if REF.exists() else None


def _d(x):
    return f"{x:.1f}".replace(".", ",")


def _delta(a, b):
    return "  —" if b is None else f"{a - b:+.1f}".replace(".", ",")


def filas(c):
    """[(provincia, hoy, 23J|None)] ordenadas por diferencia, de más subida a más bajada."""
    r = (ref(c["corte"]) or {}).get("provincias", {})
    f = [(n, v, r.get(n)) for n, v in c["provincias"].items()]
    return sorted(f, key=lambda x: -(x[1] - x[2]) if x[2] is not None else 0)


def mensaje(c):
    r = ref(c["corte"])
    linea = f"🗳 <b>Participación 29N: {_d(c['total'])} %</b>"
    if r:
        linea += f" · <b>{_delta(c['total'], r['total'])} pts</b> frente al 23J ({_d(r['total'])} %)"
    sub = CORTES[c["corte"]]
    if c["corte"] == "cierre":
        sub += f" · escrutado {_d(c['escrutado'])} % (provisional)"
    partes = [f"{linea}\n{sub}"]
    f = filas(c)
    g = [x for x in f if x[2] is not None]  # sin 23J por provincia no hay ranking
    if g:
        item = lambda x: f"{html.escape(x[0])} {_delta(x[1], x[2])}"
        partes.append("🟢 <b>Más crecen</b>\n" + "\n".join(map(item, g[:5])))
        partes.append("🔴 <b>Más bajan</b>\n" + "\n".join(map(item, g[-5:][::-1])))
    ancho = 11
    t = [f"{'Provincia':<{ancho}} {'29N':>5} {'23J':>5} {'Dif':>5}"]
    t += [f"{PROVINCIAS[n]:<{ancho}} {_d(v):>5} {_d(a) if a is not None else '—':>5} {_delta(v, a):>5}" for n, v, a in f]
    partes += [f"<pre>{html.escape(chr(10).join(t))}</pre>",
               f"<i>Fuente: {html.escape(c.get('fuente', ''))}, {html.escape(c.get('hora_dato', ''))}. "
               f"Dif = puntos frente al mismo corte del 23J. {PIE}</i>"]
    return "\n\n".join(partes)


VERDES = ("#e3f4e3", "#b5e0b5", "#7cc67c")  # suave -> intenso
ROJOS = ("#fbe3e3", "#f3b5b5", "#e57f7f")


def color(d, maximo):
    """Fondo de la celda Dif: 3 tonos según |d| frente a la mayor diferencia del corte; casi 0, sin color."""
    if d is None or not maximo or abs(d) < 0.15 * maximo:
        return ""
    nivel = min(2, int(3 * abs(d) / maximo - 1e-9))
    return (VERDES if d > 0 else ROJOS)[nivel]


def informe(cortes):
    """Una tabla con todos los cortes del día (14:00, 18:00, cierre) y su 23J."""
    cs = sorted(cortes, key=lambda c: list(CORTES).index(c["corte"]))
    e = html.escape
    cab = "".join(f"<th>{e(CORTES[c['corte']])}</th><th>23J</th><th>Dif</th>" for c in cs)
    maximo = {c["corte"]: max((abs(v - a) for _, v, a in filas(c) if a is not None), default=0) for c in cs}
    def fila(nombre, valor):
        celdas = ""
        for c in cs:
            r = ref(c["corte"]) or {}
            a = r.get("total") if nombre is None else r.get("provincias", {}).get(nombre)
            v = valor(c)
            fondo = color(None if a is None else v - a, maximo[c["corte"]]) if nombre else ""
            estilo = f" style='background-color:{fondo}'" if fondo else ""
            celdas += f"<td>{_d(v)}</td><td>{_d(a) if a is not None else '—'}</td><td{estilo}>{_delta(v, a).strip()}</td>"
        return celdas
    H = [f"<html><head><meta charset='utf-8'><style>{radar.CSS}"
         "table{border-collapse:collapse;width:100%}td,th{border:1px solid #bbb;padding:3pt 5pt;font-size:9.5pt}"
         "td{text-align:right}td:first-child{text-align:left}</style></head><body>",
         "<h1>Participación 29N por provincia</h1>",
         f"<p>Elecciones generales, 29 de noviembre de 2026. Cortes: {e(', '.join(CORTES[c['corte']] for c in cs))}. "
         "Porcentajes de participación; Dif en puntos frente al mismo corte del 23J (2023). "
         "Verde: sube; rojo: baja; cuanto más intenso, mayor la diferencia dentro de ese corte.</p>",
         f"<table><tr><th>Provincia</th>{cab}</tr>",
         f"<tr><td><b>España</b></td>{fila(None, lambda c: c['total'])}</tr>"]
    H += [f"<tr><td>{e(n)}</td>{fila(n, lambda c, n=n: c['provincias'][n])}</tr>" for n in sorted(PROVINCIAS)]
    H.append("</table>")
    fuentes = "; ".join(f"{CORTES[c['corte']]}: {c.get('fuente', '')}, {c.get('hora_dato', '')}"
                        + (f" ({_d(c['escrutado'])} % escrutado)" if c["corte"] == "cierre" else "") for c in cs)
    H.append(f"<p style='font-size:9pt;color:#444'>Fuentes: {e(fuentes)}.</p><p class='pie'>{PIE}</p></body></html>")
    return "\n".join(H)


def self_check():
    base = {n: 30.0 for n in PROVINCIAS}
    c = {"corte": "14:00", "hora_dato": "14:05", "fuente": "Ministerio del Interior", "total": 30.0,
         "provincias": dict(base, Madrid=35.0, Soria=25.0)}
    assert not errores(c), errores(c)
    assert errores(dict(c, corte="13:00"))
    assert errores(dict(c, provincias={k: v for k, v in c["provincias"].items() if k != "Ceuta"}))
    assert errores(dict(c, provincias=dict(c["provincias"], Madrid=140)))
    assert errores(dict(c, corte="cierre"))  # sin escrutado
    assert errores(dict(c, fuente="Maldita"))
    global ref
    _ref = ref
    ref = lambda corte: {"total": 32.0, "provincias": dict(base)}
    try:
        f = filas(c)
        assert f[0][0] == "Madrid" and f[-1][0] == "Soria"
        m = mensaje(c)
        assert "<pre>" in m and "−" not in m and "+5,0" in m and "-5,0" in m and "-2,0 pts" in m
        assert m.index("30,0 %") < m.index("Más crecen") < m.index("Madrid +5,0") < m.index("Más bajan") < m.index("Soria -5,0") < m.index("<pre>")
        assert color(5, 5) == VERDES[2] and color(-5, 5) == ROJOS[2] and color(1, 5) == VERDES[0] and color(0.2, 5) == "" and color(None, 5) == ""
        assert len(m) < 4000, len(m)
        assert max(len(l) for l in m[m.index("<pre>") + 5:m.index("</pre>")].split("\n")) <= 29
        x = informe([dict(c, corte="cierre", escrutado=99.0), c])
        assert x.index("Avance de las 14:00") < x.index("Participación al cierre") and "99,0 % escrutado" in x
        assert x.count("<tr>") == 2 + len(PROVINCIAS)
        assert x.count(VERDES[2]) == 2 and x.count(ROJOS[2]) == 2  # Madrid y Soria, en los dos cortes
    finally:
        ref = _ref
    print("self-check ok")


def main():
    if "--self-check" in sys.argv:
        return self_check()
    cmd, *args = sys.argv[1:] or ["-h"]
    if cmd == "validar":
        err = errores(radar.cargar(args[0]))
        print("\n".join(err) or "ok")
        sys.exit(1 if err else 0)
    elif cmd == "mensaje":
        print(mensaje(radar.cargar(args[0])))
    elif cmd == "informe":
        print(informe([radar.cargar(a) for a in args]))
    elif cmd == "enviar":
        sys.argv = ["radar.py", *sys.argv[1:]]  # mismo envío, mismos destinos y mismo modo ensayo
        radar.main()
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
