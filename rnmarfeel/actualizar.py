#!/usr/bin/env python3
"""Tablero de rendimiento de notas (Marfeel) — Diario RÍO NEGRO.

Baja los datos de la API de Marfeel, los guarda dentro de index.html y abre
el tablero en el navegador. No necesita instalar nada: solo Python 3.

Uso:
  python3 actualizar.py           # consulta Marfeel y abre el tablero
  python3 actualizar.py --demo    # arma el tablero con datos de EJEMPLO (sin Marfeel)
  python3 actualizar.py --sin-abrir

La API de Marfeel permite 1 consulta por minuto para toda la cuenta, así que
la actualización completa tarda unos 5 minutos. La clave queda en config.json,
en esta computadora; el tablero (index.html) no la guarda.
"""
import datetime as dt
import json
import os
import pathlib
import random
import re
import sys
import time
import urllib.error
import urllib.request
import webbrowser

AQUI = pathlib.Path(__file__).resolve().parent
HTML = AQUI / "index.html"
CONFIG = AQUI / "config.json"
AJUSTES = AQUI / "ajustes.json"
API = "https://api.newsroom.bi/api"
ESPERA = 62  # segundos entre consultas (límite de Marfeel: 1 por minuto)


def log(msg):
    print(msg, flush=True)


def cargar_config():
    # En GitHub Actions el usuario y la clave llegan como secretos (variables de entorno);
    # en una computadora, desde config.json.
    # ajustes.json (sin claves, se puede compartir): días y nombres de dimensiones.
    cfg = json.loads(AJUSTES.read_text(encoding="utf-8")) if AJUSTES.exists() else {}
    if CONFIG.exists():
        cfg.update(json.loads(CONFIG.read_text(encoding="utf-8")))
    for k, var in (("email", "MARFEEL_EMAIL"), ("password", "MARFEEL_PASSWORD")):
        if os.environ.get(var):
            cfg[k] = os.environ[var]
    if not cfg.get("email") and not CONFIG.exists():
        raise SystemExit(
            "Falta config.json. Copiá config.ejemplo.json como config.json y "
            "completá el email y la contraseña del usuario de API de Marfeel.")
    for k in ("email", "password"):
        if not cfg.get(k):
            raise SystemExit(f"config.json: falta '{k}'.")
    cfg.setdefault("dias", 30)
    cfg.setdefault("dimension_autor", "author")
    cfg.setdefault("dimension_seccion", "section")
    cfg.setdefault("dimension_medio", "mediumInternal")
    return cfg


def post(path, body, token=None):
    req = urllib.request.Request(
        API + path, data=json.dumps(body).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json",
                 **({"Authorization": "Bearer " + token} if token else {})})
    with urllib.request.urlopen(req, timeout=180) as r:
        return json.loads(r.read().decode("utf-8"))


def login(cfg):
    log("Conectando con Marfeel…")
    try:
        r = post("/user/signin", {"email": cfg["email"], "password": cfg["password"]})
    except urllib.error.HTTPError as e:
        raise SystemExit(f"Marfeel rechazó el usuario o la contraseña (HTTP {e.code}). "
                         "Revisá config.json.")
    if not r.get("token"):
        raise SystemExit("Marfeel no devolvió un token. ¿El usuario tiene el rol de API?")
    return r["token"]


_ultima = [0.0]


def consultar(token, nombre, body):
    """Una consulta a la API, respetando el límite de 1 por minuto y reintentando ante 429."""
    for intento in range(8):
        falta = ESPERA - (time.time() - _ultima[0])
        if falta > 0:
            log(f"  esperando {int(falta)} s por el límite de Marfeel…")
            time.sleep(falta)
        log(f"Consultando: {nombre}")
        _ultima[0] = time.time()
        try:
            return post("/dashboard/query", body, token)
        except urllib.error.HTTPError as e:
            detalle = e.read().decode("utf-8", "replace")[:300]
            if e.code == 429:
                log("  Marfeel pidió esperar (otra consulta de la cuenta usó el minuto). Reintento.")
                continue
            raise SystemExit(f"Error en la consulta '{nombre}' (HTTP {e.code}): {detalle}\n"
                             "Si menciona una dimensión, revisá los nombres en config.json "
                             "(ver LEEME, «Si algo falla»).")
    raise SystemExit(f"Marfeel siguió rechazando '{nombre}' por límite de consultas. Probá más tarde.")


def cuerpo(dims, metricas, desde, hasta, orden, limite=500, inicio=0):
    return {"dates": {"range": {"start": desde.isoformat(), "end": hasta.isoformat()}},
            "filters": [], "groupBy": dims, "metrics": metricas,
            "order": {"metric": orden, "sort": "DESC"},
            "granularity": "daily", "limit": limite, "from": inicio}


def filas(resp, dims):
    """Junta la respuesta (una lista por métrica) en filas {dims..., metrica: total, serie: {...}}."""
    out = {}
    for bloque in resp:
        met = bloque["metric"]
        actual = bloque.get("actualData") or {}
        for v in actual.get("values", []):
            f = out.setdefault(v["key"], {"_orden": len(out)})
            items = v.get("items", [])
            for i, d in enumerate(dims):
                if i < len(items):
                    f[d] = items[i].get("value")
            f[met] = v.get("total", 0)
        for punto in actual.get("data", []):
            dia = str(punto.get("label", ""))[:10]
            for k, val in punto.items():
                if k != "label" and k in out:
                    out[k].setdefault("serie_" + met, {})[dia] = val
    return sorted(out.values(), key=lambda f: f["_orden"])


def descargar(cfg):
    token = login(cfg)
    n = int(cfg["dias"])
    hoy = dt.date.today()
    desde = hoy - dt.timedelta(days=n - 1)
    desde_prev = hoy - dt.timedelta(days=2 * n - 1)
    A, S, M = cfg["dimension_autor"], cfg["dimension_seccion"], cfg["dimension_medio"]
    PV, UU, NA = "pageViewsTotal", "uniqueUsers", "newArticles"

    d_notas = ["url", "title", A, S]
    # Marfeel devuelve hasta 500 filas por consulta: se piden páginas hasta cubrir todas las notas
    # con lecturas en el período (o hasta "max_notas" de ajustes.json). Cada página es un minuto más.
    r_notas, tope = [], int(cfg.get("max_notas", 3000))
    for pagina in range(max(1, tope // 500)):
        f_pag = filas(consultar(token, f"notas (página {pagina + 1})",
                                cuerpo(d_notas, [PV, UU], desde, hoy, PV, 500, pagina * 500)), d_notas)
        r_notas += f_pag
        if len(f_pag) < 500:
            break
    r_aut = filas(consultar(token, "autores", cuerpo([A], [PV, UU, NA], desde, hoy, PV)), [A])
    # notas publicadas por cada autor en los últimos 30 días: quien no publicó nada en un mes no va al ranking
    r_act = filas(consultar(token, "autores activos (30 días)",
                            cuerpo([A], [NA], hoy - dt.timedelta(days=29), hoy, NA)), [A])
    nuevas_30 = {f.get(A): f.get(NA, 0) for f in r_act}
    # totales por día: 60 días como máximo (con rangos más largos Marfeel agrupa por semana)
    desde_dias = hoy - dt.timedelta(days=min(2 * n, 60) - 1)
    r_tot = filas(consultar(token, "totales por día", cuerpo([], [PV, UU], desde_dias, hoy, PV)), [])
    resp_med = consultar(token, "origen del tráfico", cuerpo([M], [PV, UU], desde, hoy, PV, 50))
    r_med = filas(resp_med, [M])
    # el "total" de cada métrica es el del período entero (usuarios sin duplicar)
    totales = {b["metric"]: b.get("total") for b in resp_med}
    # origen del tráfico de cada nota (una sola consulta: hasta 500 pares nota/canal, de mayor a menor)
    r_nm = filas(consultar(token, "origen por nota", cuerpo(["url", M], [PV], desde, hoy, PV)), ["url", M])
    origen_nota = {}
    for f in r_nm:
        if f.get("url"):
            origen_nota.setdefault(f["url"], []).append({"medio": f.get(M), "pv": f.get(PV, 0)})

    fechas = [(desde + dt.timedelta(days=i)).isoformat() for i in range(n)]
    serie_pv = r_tot[0].get("serie_" + PV, {}) if r_tot else {}
    serie_uu = r_tot[0].get("serie_" + UU, {}) if r_tot else {}
    return {
        "demo": False,
        "actualizado": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "desde": desde.isoformat(), "hasta": hoy.isoformat(), "dias_periodo": n, "fechas": fechas,
        "pv_periodo": totales.get(PV), "usuarios_periodo": totales.get(UU),
        "dias": [{"fecha": f, "pv": serie_pv.get(f, 0), "usuarios": serie_uu.get(f, 0)}
                 for f in sorted(serie_pv)],
        "notas": [{"url": f.get("url"), "titulo": f.get("title"), "autor": f.get(A),
                   "seccion": f.get(S), "pv": f.get(PV, 0), "usuarios": f.get(UU, 0),
                   "serie": [f.get("serie_" + PV, {}).get(d) or 0 for d in fechas],
                   "origen": origen_nota.get(f.get("url"))} for f in r_notas],
        "autores": [{"autor": f.get(A), "pv": f.get(PV, 0), "usuarios": f.get(UU, 0),
                     "notas_nuevas": nuevas_30.get(f.get(A), 0), "serie": f.get("serie_" + PV, {})} for f in r_aut],
        "origen": [{"medio": f.get(M), "pv": f.get(PV, 0), "usuarios": f.get(UU, 0)} for f in r_med],
    }


def descargar_archivo(cfg):
    """Todas las notas con lecturas en el período, solo con totales (sin series): para el buscador.
    Es pesado (una consulta por cada 500 notas), por eso corre una vez por día."""
    token = login(cfg)
    n, hoy = int(cfg["dias"]), dt.date.today()
    desde = hoy - dt.timedelta(days=n - 1)
    A, S = cfg["dimension_autor"], cfg["dimension_seccion"]
    PV, UU = "pageViewsTotal", "uniqueUsers"
    dims, notas = ["url", "title", A, S], []
    for pagina in range(max(1, int(cfg.get("max_archivo", 20000)) // 500)):
        f_pag = filas(consultar(token, f"archivo (página {pagina + 1})",
                                cuerpo(dims, [PV, UU], desde, hoy, PV, 500, pagina * 500)), dims)
        notas += [[f.get("url"), f.get("title"), f.get(A), f.get(S), f.get(PV, 0), f.get(UU, 0)] for f in f_pag]
        if len(f_pag) < 500:
            break
    return {"actualizado": dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "desde": desde.isoformat(),
            "hasta": hoy.isoformat(), "columnas": ["url", "titulo", "autor", "seccion", "pv", "usuarios"],
            "notas": notas}


def descargar_publicaciones(cfg, previo, nuevos):
    """Notas publicadas por día (fecha de publicación que Marfeel toma del JSON-LD de cada nota).
    Los días viejos no cambian: se conservan del archivo anterior y solo se piden hoy, ayer
    y hasta «nuevos» días que falten. Una consulta por día (más páginas si hay más de 500 notas)."""
    import collections
    token = login(cfg)
    n, hoy = int(cfg.get("dias_publicaciones", 30)), dt.date.today()
    desde = hoy - dt.timedelta(days=n - 1)
    A, S, PV = cfg["dimension_autor"], cfg["dimension_seccion"], "pageViewsTotal"
    dims = ["url", "title", A, S, "publishDate"]
    dias = {k: v for k, v in ((previo or {}).get("dias") or {}).items() if k >= desde.isoformat()}
    faltan = [hoy - dt.timedelta(days=i) for i in range(2, n) if (hoy - dt.timedelta(days=i)).isoformat() not in dias]
    pedir = [hoy, hoy - dt.timedelta(days=1)] + faltan[:max(0, nuevos)]
    horas = collections.Counter()
    for d in pedir:
        notas, vistas = [], set()
        for pagina in range(20):
            body = cuerpo(dims, [PV], d, hoy, PV, 500, pagina * 500)
            body["filters"] = [{"filter": "publishDate", "op": "like", "value": d.isoformat()}]
            nombre = f"publicadas el {d:%d/%m}" + (f" (página {pagina + 1})" if pagina else "")
            f_pag = filas(consultar(token, nombre, body), dims)
            for f in f_pag:
                pub = str(f.get("publishDate") or "")
                if not pub.startswith(d.isoformat()) or f.get("url") in vistas:
                    continue
                vistas.add(f.get("url"))
                horas[pub[11:13]] += 1
                notas.append([f.get("url"), f.get("title"), f.get(A), f.get(S), pub[11:16]])
            if len(f_pag) < 500:
                break
        dias[d.isoformat()] = notas
    # solo cantidades por hora (sin contenidos): sirve para ver en qué huso horario viene la fecha
    log("Notas por hora de publicación: " + " ".join(f"{h}h:{horas[h]}" for h in sorted(horas)))
    return {"actualizado": dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "desde": desde.isoformat(),
            "hasta": hoy.isoformat(), "columnas": ["url", "titulo", "autor", "seccion", "hora"],
            "dias": dict(sorted(dias.items())), "faltan": max(0, len(faltan) - max(0, nuevos))}


def descifrar(C, usuarios):
    """Abre un archivo publicado antes (con la contraseña de cualquiera de los usuarios)."""
    import base64
    import hashlib
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    d = base64.b64decode
    por_id = {u["id"]: u for u in C.get("usuarios", [])}
    for u, c in usuarios:
        uid = hashlib.sha256(("rnmarfeel:" + u.lower()).encode("utf-8")).hexdigest()
        e = por_id.get(uid)
        if not e:
            continue
        sal = hashlib.sha256(("rnmarfeel-sal:" + uid).encode("utf-8")).digest()[:16]
        kek = hashlib.pbkdf2_hmac("sha256", c.encode("utf-8"), sal, C["iter"], 32)
        try:
            clave = AESGCM(kek).decrypt(d(e["iv"]), d(e["k"]), uid.encode("utf-8"))
            return json.loads(AESGCM(clave).decrypt(d(C["iv"]), d(C["ct"]), None))
        except Exception:
            continue
    return None


def demo(n=30):
    """Datos de EJEMPLO, claramente rotulados, para ver el diseño sin conectar Marfeel."""
    rnd = random.Random(7)
    hoy = dt.date.today()
    fechas = [(hoy - dt.timedelta(days=i)).isoformat() for i in range(2 * n - 1, -1, -1)]
    autores = [f"Autor/a de ejemplo {c}" for c in "ABCDEFGHIJ"]
    secciones = ["Sección 1", "Sección 2", "Sección 3", "Sección 4", "Sección 5"]
    notas = []
    for i in range(140):
        nace = rnd.randint(0, len(fechas) - 1)
        peso = rnd.lognormvariate(7, 1.1)
        serie = {}
        for j, f in enumerate(fechas[-n:]):
            k = len(fechas) - n + j - nace
            if k >= 0:
                serie[f] = int(peso * (0.55 ** k) * rnd.uniform(.7, 1.3))
        pv = sum(serie.values())
        if pv <= 0:
            continue
        notas.append({"url": f"https://example.com/nota-de-ejemplo-{i + 1}",
                      "titulo": f"Nota de ejemplo {i + 1}", "autor": rnd.choice(autores),
                      "seccion": rnd.choice(secciones), "pv": pv,
                      "usuarios": int(pv * rnd.uniform(.6, .85)), "serie": serie})
    notas.append({"url": "https://example.com/", "titulo": "Portada (ejemplo)", "autor": None,
                  "seccion": None, "pv": 90000, "usuarios": 40000,
                  "serie": {f: 3000 for f in fechas[-n:]}})
    for x in notas:
        pesos = [("search", rnd.uniform(.1, .6)), ("social", rnd.uniform(.05, .6)), ("direct", rnd.uniform(.05, .3)),
                 ("internal", rnd.uniform(.03, .2)), ("referral", rnd.uniform(0, .08))]
        t = sum(w for _, w in pesos)
        x["origen"] = [{"medio": m, "pv": int(x["pv"] * w / t)} for m, w in pesos]
    notas.sort(key=lambda x: -x["pv"])
    dias = []
    for f in fechas:
        pv = int(rnd.uniform(38000, 62000) * (0.75 if dt.date.fromisoformat(f).weekday() >= 5 else 1))
        dias.append({"fecha": f, "pv": pv, "usuarios": int(pv * .55)})
    aut = {}
    for x in notas:
        if not x["autor"]:
            continue
        a = aut.setdefault(x["autor"], {"autor": x["autor"], "pv": 0, "usuarios": 0, "notas_nuevas": 0, "serie": {}})
        a["pv"] += x["pv"]; a["usuarios"] += x["usuarios"]; a["notas_nuevas"] += 1
        for f, v in x["serie"].items():
            a["serie"][f] = a["serie"].get(f, 0) + v
    tot = sum(d["pv"] for d in dias[-n:])
    origen = [{"medio": m, "pv": int(tot * p), "usuarios": int(tot * p * .5)} for m, p in
              [("search", .38), ("social", .27), ("direct", .2), ("internal", .1), ("referral", .05)]]
    return {"demo": True, "actualizado": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
            "desde": fechas[-n], "hasta": fechas[-1], "dias_periodo": n,
            "pv_periodo": tot, "usuarios_periodo": int(tot * .42),
            "dias": dias, "notas": notas,
            "autores": sorted(aut.values(), key=lambda a: -a["pv"]), "origen": origen}


def inyectar(datos):
    html = HTML.read_text(encoding="utf-8")
    texto = json.dumps(datos, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    bloque = '<script id="datos" type="application/json">' + texto + "</script>"
    html, k = re.subn(r'<script id="datos" type="application/json">.*?</script>',
                      lambda m: bloque, html, flags=re.S)
    if k != 1:
        raise SystemExit('No encontré el bloque <script id="datos"> en index.html')
    HTML.write_text(html, encoding="utf-8")


ITERACIONES = 600_000
VACIO = {"demo": False, "actualizado": None, "desde": None, "hasta": None, "dias_periodo": 30,
         "dias": [], "notas": [], "autores": [], "origen": []}


def leer_usuarios():
    """Usuarios del tablero, una línea «usuario:contraseña» cada uno.
    En GitHub Actions vienen del secreto MARFEEL_USUARIOS; en una computadora, de "usuarios" en config.json."""
    texto = os.environ.get("MARFEEL_USUARIOS")
    if texto is None and CONFIG.exists():
        texto = "\n".join(json.loads(CONFIG.read_text(encoding="utf-8")).get("usuarios", []))
    out = []
    for linea in (texto or "").splitlines():
        if ":" in linea and linea.split(":", 1)[0].strip():
            u, c = linea.split(":", 1)
            out.append((u.strip(), c.strip()))
    return out


def cifrar(datos, usuarios):
    """AES-GCM con una clave al azar; esa clave se guarda una vez por usuario, cifrada con PBKDF2 de su contraseña.
    En la página no queda ni la clave ni las contraseñas: solo texto cifrado."""
    import base64
    import hashlib
    import secrets
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    b64 = lambda b: base64.b64encode(b).decode()
    clave, iv = AESGCM.generate_key(bit_length=256), secrets.token_bytes(12)
    texto = json.dumps(datos, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    entradas = []
    for u, c in usuarios:
        uid = hashlib.sha256(("rnmarfeel:" + u.lower()).encode("utf-8")).hexdigest()
        sal = hashlib.sha256(("rnmarfeel-sal:" + uid).encode("utf-8")).digest()[:16]
        kek = hashlib.pbkdf2_hmac("sha256", c.encode("utf-8"), sal, ITERACIONES, 32)
        ivu = secrets.token_bytes(12)
        entradas.append({"id": uid, "iv": b64(ivu), "k": b64(AESGCM(kek).encrypt(ivu, clave, uid.encode("utf-8")))})
    return {"cifrado": True, "iter": ITERACIONES, "usuarios": entradas,
            "iv": b64(iv), "ct": b64(AESGCM(clave).encrypt(iv, texto, None))}


def main():
    argv = sys.argv[1:]
    args = set(argv)
    modo = argv[argv.index("--modo") + 1] if "--modo" in argv else "rapido"
    salida = pathlib.Path(argv[argv.index("--salida") + 1]) if "--salida" in argv else None
    usuarios = leer_usuarios()
    if (os.environ.get("GITHUB_ACTIONS") or salida) and not usuarios:
        # en la web pública nunca se publican datos sin cifrar
        log("::warning::Falta el secreto MARFEEL_USUARIOS: no se publican datos hasta cargarlo.")
        return
    if modo == "publicaciones":
        ruta_previa = pathlib.Path(argv[argv.index("--previo") + 1]) if "--previo" in argv else None
        nuevos = int(argv[argv.index("--nuevos") + 1]) if "--nuevos" in argv else 3
        previo = None
        if ruta_previa and ruta_previa.exists() and ruta_previa.stat().st_size:
            previo = descifrar(json.loads(ruta_previa.read_text(encoding="utf-8")), usuarios)
        datos = descargar_publicaciones(cargar_config(), previo, nuevos)
        total = sum(len(v) for v in datos["dias"].values())
        resumen = f"Listo: notas publicadas de {len(datos['dias'])} días ({total} notas); faltan {datos['faltan']} días."
    elif modo == "archivo":
        datos = descargar_archivo(cargar_config())
        resumen = f"Listo: archivo con {len(datos['notas'])} notas, del {datos['desde']} al {datos['hasta']}."
    else:
        datos = demo() if "--demo" in args else descargar(cargar_config())
        resumen = (f"Listo: {len(datos['notas'])} notas, {len(datos['autores'])} autores, "
                   f"del {datos['desde']} al {datos['hasta']}.")
    if usuarios:
        datos = cifrar(datos, usuarios)
        resumen += f" Cifrado para {len(usuarios)} usuarios."
    if salida:
        # versión web: los datos (cifrados) van a un archivo aparte, no dentro de la página
        salida.mkdir(parents=True, exist_ok=True)
        nombre = {"archivo": "archivo.json", "publicaciones": "publicaciones.json"}.get(modo, "ultimo.json")
        (salida / nombre).write_text(
            json.dumps(datos, separators=(",", ":")), encoding="utf-8")
    elif modo == "rapido":
        inyectar(datos)
    log(resumen)
    if "--sin-abrir" not in args:
        webbrowser.open(HTML.as_uri())


if __name__ == "__main__":
    main()
