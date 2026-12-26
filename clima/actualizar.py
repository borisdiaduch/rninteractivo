import calendar
import json
import os
import sys
import time
import urllib.request

LAT, LON = -40.81, -65.09
URL = os.environ.get(
    "CLIMA_URL",
    f"https://api.met.no/weatherapi/locationforecast/2.0/compact?lat={LAT}&lon={LON}",
)
AGENTE = "rninteractivo/1.0 https://github.com/borisdiaduch/rninteractivo"


def bajar():
    pedido = urllib.request.Request(URL, headers={"User-Agent": AGENTE})
    with urllib.request.urlopen(pedido, timeout=30) as respuesta:
        return json.load(respuesta)


def horas_de(pronostico):
    horas = {}
    for paso in pronostico["properties"]["timeseries"]:
        proxima = paso["data"].get("next_1_hours")
        if not proxima:
            continue
        momento = calendar.timegm(time.strptime(paso["time"], "%Y-%m-%dT%H:%M:%SZ"))
        temperatura = paso["data"]["instant"]["details"]["air_temperature"]
        horas[momento] = [momento, round(temperatura), proxima["summary"]["symbol_code"]]
    return horas


def main(salida, previo=None):
    horas = {}
    if previo and os.path.exists(previo):
        with open(previo, encoding="utf-8") as archivo:
            horas = {h[0]: h for h in json.load(archivo)["horas"]}
    nuevas = horas_de(bajar())
    if len(nuevas) < 12:
        sys.exit("El pronóstico llegó incompleto")
    horas.update(nuevas)
    ahora = int(time.time())
    datos = {
        "actualizado": ahora,
        "horas": [horas[m] for m in sorted(horas) if m > ahora - 30 * 3600],
    }
    os.makedirs(os.path.dirname(salida) or ".", exist_ok=True)
    with open(salida, "w", encoding="utf-8") as archivo:
        json.dump(datos, archivo, separators=(",", ":"))


if __name__ == "__main__":
    main(*sys.argv[1:])
