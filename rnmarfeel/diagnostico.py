#!/usr/bin/env python3
"""Prueba qué permite la API de Marfeel (granularidad, antigüedad, fecha de publicación).

El registro de GitHub Actions es público: este script SOLO escribe datos de estructura
(cantidad de intervalos, si hay o no datos, formato de las fechas, nombres de campos y
códigos HTTP). Nunca escribe cifras, títulos, autores ni URLs.
"""
import datetime as dt
import re
import sys
import urllib.error

sys.path.insert(0, __file__.rsplit("/", 1)[0])
import actualizar as a  # noqa: E402

cfg = a.cargar_config()
token = a.login(cfg)
hoy = dt.date.today()
ayer = hoy - dt.timedelta(days=1)
A = cfg["dimension_autor"]


def q(nombre, dims, metricas, desde, hasta, gran="daily", filtros=None, limite=5):
    body = a.cuerpo(dims, metricas, desde, hasta, metricas[0], limite)
    body["granularity"] = gran
    if filtros:
        body["filters"] = filtros
    try:
        return a.consultar(token, nombre, body)
    except SystemExit as e:
        msg = str(e)
        codigo = re.search(r"HTTP (\d+)", msg)
        print(f"  -> rechazada (HTTP {codigo.group(1) if codigo else '?'})")
        return None


def intervalos(resp):
    datos = (resp[0].get("actualData") or {}).get("data", []) if resp else []
    etiquetas = sorted(str(p.get("label", "")) for p in datos)
    if not etiquetas:
        return "sin intervalos"
    try:
        f = [dt.datetime.fromisoformat(e[:19]) for e in etiquetas]
        pasos = sorted({int((f[i + 1] - f[i]).total_seconds() // 3600) for i in range(len(f) - 1)})
    except ValueError:
        pasos = ["?"]
    return f"{len(etiquetas)} intervalos, paso (horas): {pasos}, formato de etiqueta: «{re.sub(r'[0-9]', '9', etiquetas[0])}»"


def hay_datos(resp):
    return "con datos" if resp and any((b.get("total") or 0) > 0 for b in resp) else "sin datos"


import collections

# Respuestas no-JSON (filtro mal armado) se cuentan como rechazo, sin cortar el diagnóstico
_post = a.post
def post_seguro(path, body, token=None):
    try:
        return _post(path, body, token)
    except ValueError:
        raise SystemExit("HTTP 0 (respuesta vacía o no JSON)")
a.post = post_seguro

def filas_de(resp):
    return (resp[0].get("actualData") or {}).get("values", []) if resp else []

print("== A. Fecha de publicación por nota (groupBy url + publishDate, últimos 3 días)")
r = q("url + publishDate", ["url", "publishDate"], ["pageViewsTotal"], hoy - dt.timedelta(days=2), hoy, limite=500)
v = filas_de(r)
urls = collections.Counter(x["items"][0]["value"] for x in v if x.get("items"))
fechas = [x["items"][1]["value"] for x in v if len(x.get("items", [])) > 1]
vacias = sum(1 for f in fechas if not f or str(f).lower() in ("unknown", "(not set)", "none"))
print(f"  {len(v)} filas, urls repetidas: {sum(1 for c in urls.values() if c > 1)}, sin fecha: {vacias}, "
      f"formatos: {sorted({re.sub(r'[0-9]', '9', str(f)) for f in fechas})[:4]}")

print("== B. Filtro por fecha de publicación (distintos formatos)")
for op, valor in (("gt", (hoy - dt.timedelta(days=3)).isoformat() + "T00:00:00"),
                  ("gt", (hoy - dt.timedelta(days=3)).isoformat()),
                  ("like", ayer.isoformat())):
    r = q(f"filtro publishDate {op}", ["url"], ["pageViewsTotal"], hoy - dt.timedelta(days=2), hoy,
          filtros=[{"filter": "publishDate", "op": op, "value": valor}], limite=500)
    if r is not None:
        print(f"  {op} «{re.sub(r'[0-9]', '9', valor)}»: {len(filas_de(r))} filas")

print("== C. ¿newArticles por autor y día coincide con contar notas por fecha de publicación?")
r1 = q("newArticles por autor (7 días)", [A], ["newArticles"], hoy - dt.timedelta(days=6), hoy, limite=500)
serie = collections.Counter()
for b in (r1 or []):
    for p in (b.get("actualData") or {}).get("data", []):
        for k, val in p.items():
            if k != "label" and val:
                serie[(k, str(p["label"])[:10])] += val
claves = {x["key"]: x["items"][0]["value"] for x in filas_de(r1) if x.get("items")}
conteo = collections.Counter()
for pagina in range(6):
    r2 = q(f"notas autor+fecha (pág. {pagina + 1})", ["url", A, "publishDate"], ["pageViewsTotal"],
           hoy - dt.timedelta(days=6), hoy, limite=500)
    if r2 is None:
        break
    body = filas_de(r2)
    for x in body:
        it = x.get("items", [])
        if len(it) > 2 and str(it[2]["value"])[:10] >= (hoy - dt.timedelta(days=6)).isoformat():
            conteo[(it[1]["value"], str(it[2]["value"])[:10])] += 1
    break  # sin paginación en esta prueba: alcanza para comparar
nuevas = collections.Counter({(claves.get(k, k), d): v for (k, d), v in serie.items()})
pares = set(nuevas) | set(conteo)
iguales = sum(1 for p in pares if nuevas.get(p, 0) == conteo.get(p, 0))
print(f"  pares autor-día: {len(pares)}, coinciden: {iguales}, "
      f"newArticles total vs notas contadas: {'mayor' if sum(nuevas.values()) > sum(conteo.values()) else 'menor o igual'}")
print("Fin del diagnóstico.")
