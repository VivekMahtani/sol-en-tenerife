"""Descarga las predicciones públicas de AEMET (XML) y las resume por municipio.

AEMET autoriza la reutilización, también comercial, citándola como fuente:
https://www.aemet.es/es/nota_legal
"""
import math
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Atlantic/Canary")
BASE = "https://www.aemet.es/xml/"

# Código de cielo de AEMET -> (icono/estado, parte de la hora con sol). La parte de sol es estimación nuestra.
CIELO = {11: ("despejado", 1), 12: ("poco", .85), 13: ("intervalos", .6), 14: ("nuboso", .3), 15: ("muy", .15),
         16: ("cubierto", 0), 17: ("altas", .75), 81: ("niebla", .1), 82: ("bruma", .6), 83: ("calima", .5)}
for decena, estado in ((2, "lluvia"), (4, "lluvia"), (3, "nieve"), (7, "nieve"), (5, "tormenta"), (6, "tormenta")):
    for unidad, sol in ((1, .5), (2, .4), (3, .4), (4, .2), (5, .1), (6, 0)):
        CIELO[decena * 10 + unidad] = (estado, sol)


def numero(nodo):
    texto = (nodo.text or "").strip() if nodo is not None else ""
    return int(float(texto)) if texto.lstrip("-").replace(".", "", 1).isdigit() else None


def cielo(nodo):
    texto = (nodo.text or "").strip().rstrip("n") if nodo is not None else ""
    return int(texto) if texto.isdigit() else None


def leer_horas(xml):
    """Predicción horaria: lista de {t, cielo, temp, viento, prob}."""
    horas = []
    for dia in ET.fromstring(xml).iter("dia"):
        def por_periodo(etiqueta):
            return {n.get("periodo"): n for n in dia.findall(etiqueta)}
        cielos, vientos, probs = por_periodo("estado_cielo"), por_periodo("viento"), por_periodo("prob_precipitacion")
        for p, n in sorted(por_periodo("temperatura").items()):
            temp = numero(n)
            if temp is None:
                continue
            h = int(p)
            prob = next((numero(v) for k, v in probs.items() if int(k[:2]) <= h < (int(k[2:]) or 24)), None)
            viento = vientos.get(p)
            horas.append({"t": f"{dia.get('fecha')}T{p}", "cielo": cielo(cielos.get(p)), "temp": temp,
                          "viento": numero(viento.find("velocidad")) if viento is not None else None, "prob": prob})
    return horas


def leer_dias(xml):
    """Predicción diaria: lista de {fecha, cielo, max, min, viento, prob}."""
    dias = []
    for dia in ET.fromstring(xml).iter("dia"):
        def valor(etiqueta):
            nodos = dia.findall(etiqueta)
            entero = [n for n in nodos if n.get("periodo") in (None, "00-24")]
            return entero[0] if entero else None
        viento = valor("viento")
        fila = {"fecha": dia.get("fecha"), "cielo": cielo(valor("estado_cielo")),
                "max": numero(dia.find("temperatura/maxima")), "min": numero(dia.find("temperatura/minima")),
                "viento": numero(viento.find("velocidad")) if viento is not None else None,
                "prob": numero(valor("prob_precipitacion"))}
        if fila["max"] is not None and fila["min"] is not None:
            dias.append(fila)
    return dias


def leer_playa(xml):
    """Predicción de playa: {fecha: {olas, agua, uv, max}}. Olas: 310 débil, 320 moderado, 330 fuerte."""
    raiz = ET.fromstring(xml)
    salida = {}
    for dia in raiz.iter("dia"):
        def dato(etiqueta, atributo):
            n = dia.find(etiqueta)
            v = n.get(atributo) if n is not None else None
            return int(v) if v and v.isdigit() else None
        f = dia.get("fecha")
        olas = [v for v in (dato("oleaje", "f1"), dato("oleaje", "f2")) if v]
        salida[f"{f[:4]}-{f[4:6]}-{f[6:]}"] = {"olas": max(olas) if olas else None, "agua": dato("t_agua", "valor1"), "uv": dato("uv_max", "valor1"),
                                                    "max": dato("t_maxima", "valor1")}
    return salida


def bajar(ruta):
    pet = urllib.request.Request(BASE + ruta, headers={"User-Agent": "sol-en-tenerife/1.0"})
    for intento in range(3):
        try:
            with urllib.request.urlopen(pet, timeout=30) as r:
                time.sleep(.4)  # sin prisas: no queremos cargar los servidores de AEMET
                return r.read()
        except OSError:
            if intento == 2:
                raise
            time.sleep(5)


def descargar(municipios):
    datos = {"generado": datetime.now(timezone.utc).isoformat(timespec="minutes"), "municipios": {}}
    for m in municipios:
        horas = bajar(f"municipios_h/localidad_h_{m['ine']}.xml")
        datos["elaborado"] = max(datos.get("elaborado", ""), ET.fromstring(horas).findtext("elaborado", ""))
        datos["municipios"][m["id"]] = {
            "horas": leer_horas(horas), "dias": leer_dias(bajar(f"municipios/localidad_{m['ine']}.xml")),
            "playa": leer_playa(bajar(f"playas/play_v2_{m['playa'][0]}.xml")) if m["playa"] else {}}
    return datos


def sol_del_dia(fecha, lat=28.3, lon=-16.6):
    """Salida y puesta del sol en hora canaria."""
    n = fecha.timetuple().tm_yday
    b = 2 * math.pi * (n - 81) / 364
    ecuacion = 9.87 * math.sin(2 * b) - 7.53 * math.cos(b) - 1.5 * math.sin(b)
    decl = math.radians(23.45) * math.sin(2 * math.pi * (284 + n) / 365)
    la = math.radians(lat)
    cos_h = (math.sin(math.radians(-0.833)) - math.sin(la) * math.sin(decl)) / (math.cos(la) * math.cos(decl))
    medio = math.degrees(math.acos(cos_h)) * 4
    base = datetime(fecha.year, fecha.month, fecha.day, tzinfo=timezone.utc)
    return tuple((base + timedelta(minutes=720 - 4 * lon - ecuacion + s * medio)).astimezone(TZ) for s in (-1, 1))


def horas_de_luz(fecha):
    alba, ocaso = sol_del_dia(fecha)
    return [h for h in range(24) if alba <= datetime(fecha.year, fecha.month, fecha.day, h, 30, tzinfo=TZ) <= ocaso]


def resumen(m, datos, fecha, desde=0):
    """Sol, viento y consejo de las horas de luz de un día; None si faltan datos."""
    por_t = {h["t"]: h for h in datos["horas"]}
    luz = [h for h in horas_de_luz(fecha) if h >= desde]
    filas = [por_t.get(f"{fecha}T{h:02d}") for h in luz]
    filas = [f for f in filas if f and f["cielo"] in CIELO and f["viento"] is not None]
    if len(luz) < 3 or len(filas) < .8 * len(luz):
        return None
    # Si AEMET deja alguna hora sin dato, se reparte la media de las demás.
    pct = sum(CIELO[f["cielo"]][1] for f in filas) / len(filas)
    viento = sum(f["viento"] for f in filas) / len(filas)
    mar = datos["playa"].get(str(fecha), {"olas": None, "agua": None, "uv": None})
    # En municipios con mucha pendiente la playa está más templada que el pueblo, así que manda la máxima de la playa.
    pueblo = max(f["temp"] for f in filas)
    costa = mar.get("max") if mar.get("max") is not None else pueblo
    r = {"sol": round(pct * len(luz), 1), "luz": len(luz), "pct": pct, "viento": round(viento),
         "viento_max": max(f["viento"] for f in filas), "max": pueblo, "costa": costa,
         "prob": max((f["prob"] or 0) for f in filas), "mar": mar,
         "nota": pct * len(luz) - .1 * max(0, viento - 15)}
    r["plan"] = ("lluvia" if r["prob"] >= 50 else "nubes" if pct < .55 else "ventoso" if viento >= 25
                 else "paseo" if not m["playa"] or costa < 20 else "olas" if mar.get("olas") == 330 else "playa")
    return r
