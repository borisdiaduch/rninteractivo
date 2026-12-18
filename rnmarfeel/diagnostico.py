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


print("== 1. Granularidad según el largo del período (pedida: daily)")
for dias in (30, 90, 120):
    r = q(f"granularidad {dias} días", [], ["pageViewsTotal"], hoy - dt.timedelta(days=dias - 1), hoy)
    print(f"  {dias} días: {intervalos(r)}")
r = q("granularidad horaria 2 días", [], ["pageViewsTotal"], ayer, hoy, gran="hourly")
print(f"  2 días, hourly: {intervalos(r)}")

print("== 2. Antigüedad de los datos (un día suelto)")
for dias_atras in (365, 730):
    d = hoy - dt.timedelta(days=dias_atras)
    r = q(f"antigüedad {dias_atras} días", [], ["pageViewsTotal"], d, d)
    print(f"  hace {dias_atras} días ({d}): {hay_datos(r)}")

print("== 3. Fecha de publicación")
r = q("publishDate como agrupación", ["publishDate"], ["newArticles"], ayer, ayer)
if r:
    vals = (r[0].get("actualData") or {}).get("values", [])
    ej = vals[0]["items"][0]["value"] if vals and vals[0].get("items") else ""
    print(f"  groupBy publishDate: {len(vals)} filas, formato del valor: «{re.sub(r'[0-9]', '9', str(ej))}»")
r = q("autores con filtro publishDate", [A], ["newArticles"], ayer, ayer,
      filtros=[{"filter": "publishDate", "op": "eq", "value": ayer.isoformat()}])
if r:
    vals = (r[0].get("actualData") or {}).get("values", [])
    print(f"  autores filtrando publishDate = ayer: {len(vals)} filas, newArticles > 0: {any((v.get('total') or 0) > 0 for v in vals)}")
r = q("notas con filtro publishDate", ["url"], ["pageViewsTotal"], ayer, hoy,
      filtros=[{"filter": "publishDate", "op": "eq", "value": ayer.isoformat()}], limite=500)
if r:
    vals = (r[0].get("actualData") or {}).get("values", [])
    print(f"  notas publicadas ayer (filtro publishDate): {len(vals)} filas")
print("Fin del diagnóstico.")
