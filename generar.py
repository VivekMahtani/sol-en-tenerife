"""Genera la web completa en la carpeta sitio/.

  python generar.py              descarga la predicción de AEMET y genera la web
  python generar.py --guardados  usa la última predicción guardada, sin internet
"""
import json
import math
import shutil
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

import aemet
import solar
from municipios import MUNICIPIOS, TAMBIEN
from textos import IDIOMAS

RAIZ = Path(__file__).parent
SITIO = RAIZ / "sitio"
CACHE = RAIZ / "datos" / "prevision.json"
CONFIG = json.loads((RAIZ / "config.json").read_text(encoding="utf-8"))
URL = CONFIG["url"].rstrip("/")

ICONO = {"despejado": "sol", "poco": "sol", "altas": "solnube", "intervalos": "solnube", "nuboso": "nube", "muy": "nube", "cubierto": "nube",
         "lluvia": "lluvia", "nieve": "nieve", "tormenta": "tormenta", "niebla": "niebla", "bruma": "niebla", "calima": "niebla"}
FONDO = {"sol": "f-sol", "solnube": "f-claros", "nube": "f-nubes", "lluvia": "f-lluvia", "nieve": "f-lluvia", "tormenta": "f-lluvia", "niebla": "f-nubes"}


def aspecto(codigo, noche=False):
    estado = aemet.CIELO.get(codigo, ("intervalos", 0))[0]
    icono = ICONO[estado]
    fondo = FONDO[icono]
    if noche:
        fondo = "f-noche" if icono in ("sol", "solnube") else "f-nochenubes"
        icono = {"sol": "luna", "solnube": "lunanube"}.get(icono, icono)
    return {"estado": estado, "icono": icono, "fondo": fondo}


def punto(lon, lat):
    return round((lon + 16.915) * math.cos(math.radians(28.3)) * 780 + 30, 1), round((28.585 - lat) * 780 + 24, 1)


def escala(t):
    """Color de la barra de temperaturas, de frío a calor."""
    tramos = [(0, (90, 170, 255)), (12, (90, 215, 225)), (18, (150, 220, 120)), (23, (255, 214, 60)), (29, (255, 150, 40)), (37, (240, 70, 50))]
    t = max(0, min(37, t))
    for (a, ca), (b, cb) in zip(tramos, tramos[1:]):
        if t <= b:
            return "#%02x%02x%02x" % tuple(round(x + (y - x) * (t - a) / (b - a)) for x, y in zip(ca, cb))


def preparar(datos):
    ahora = datetime.fromisoformat(datos["generado"]).astimezone(aemet.TZ)
    # El día protagonista es hoy mientras queden al menos 3 horas de luz; después, mañana.
    for salto in (0, 1):
        fecha = ahora.date() + timedelta(days=salto)
        res = {m["id"]: aemet.resumen(m, datos["municipios"][m["id"]], fecha, ahora.hour if salto == 0 else 0) for m in MUNICIPIOS}
        if all(res.values()):
            break
    else:
        sys.exit("La predicción está incompleta; no se genera la web para no publicar datos falsos.")

    fichas = {}
    for m in MUNICIPIOS:
        d = datos["municipios"][m["id"]]
        horas = []
        for h in d["horas"]:
            cuando = datetime.strptime(h["t"], "%Y-%m-%dT%H").replace(tzinfo=aemet.TZ)
            if cuando + timedelta(hours=1) <= ahora or h["cielo"] is None:
                continue
            alba, ocaso = aemet.sol_del_dia(cuando.date())
            noche = not alba <= cuando + timedelta(minutes=30) <= ocaso
            horas.append({**h, "hora": cuando.hour, "iso": cuando.isoformat(), **aspecto(h["cielo"], noche)})
        dias = [{**x, "f": date.fromisoformat(x["fecha"]), **aspecto(x["cielo"])} for x in d["dias"] if x["fecha"] >= str(ahora.date())]
        lo, hi = min(x["min"] for x in dias), max(x["max"] for x in dias)
        for x in dias:
            x["izq"] = round((x["min"] - lo) / max(1, hi - lo) * 100)
            x["ancho"] = max(6, round((x["max"] - x["min"]) / max(1, hi - lo) * 100))
        pct = res[m["id"]]["pct"]
        tono, icono_dia = ("f-sol", "sol") if pct >= .75 else ("f-claros", "solnube") if pct >= .5 else ("f-nubes", "nube")
        x, y = punto(m["lon"], m["lat"])
        fichas[m["id"]] = {**m, "r": res[m["id"]], "tono": tono, "icono_dia": icono_dia, "horas": horas[:30], "dias": dias, "x": x, "y": y, "hoy": next((q for q in dias if q["f"] == fecha), dias[0])}

    for f in fichas.values():
        vecinos = sorted(fichas.values(), key=lambda g: (g["x"] - f["x"]) ** 2 + (g["y"] - f["y"]) ** 2)
        f["cerca"] = [g["id"] for g in vecinos[1:5]]

    orden = sorted(fichas.values(), key=lambda f: -f["r"]["nota"])
    # Para la mejor costa: con playa de referencia, sin oleaje fuerte y a 20 grados o más, si la hay.
    costa = [f for f in orden if f["playa"]]
    mejor = next((f for f in costa if f["r"]["plan"] == "playa"), costa[0])
    lados = {}
    for lado in ("norte", "sur"):
        rs = [f["r"] for f in fichas.values() if f["lado"] == lado]
        lados[lado] = {"n": len(rs), **{k: sum(r[k] for r in rs) / len(rs) for k in ("sol", "viento", "max", "nota")}}
    dif = lados["norte"]["nota"] - lados["sur"]["nota"]
    alba, ocaso = aemet.sol_del_dia(fecha)
    return {"ahora": ahora, "fecha": fecha, "es_hoy": salto == 0, "fichas": fichas, "orden": orden, "mejor": mejor, "lados": lados,
            "gana": "norte" if dif >= .7 else "sur" if dif <= -.7 else None, "alba": alba, "ocaso": ocaso,
            "elaborado": datetime.fromisoformat(datos["elaborado"]), "iso": datos["generado"]}


def main():
    if "--guardados" in sys.argv:
        datos = json.loads(CACHE.read_text(encoding="utf-8"))
    else:
        datos = aemet.descargar(MUNICIPIOS)
        CACHE.write_text(json.dumps(datos), encoding="utf-8")
    info = preparar(datos)
    costa = json.loads((RAIZ / "datos" / "costa.json").read_text())
    isla = "M" + "L".join("%s %s" % punto(*c) for c in costa) + "Z"

    env = Environment(loader=FileSystemLoader(RAIZ / "plantillas"), autoescape=True, undefined=StrictUndefined, trim_blocks=True, lstrip_blocks=True)
    shutil.rmtree(SITIO, ignore_errors=True)
    shutil.copytree(RAIZ / "estatico", SITIO / "estatico", dirs_exist_ok=True)

    paginas = [("portada.html", {i: "" for i in IDIOMAS}, None),
               ("comparar.html", {i: t["r_comp"] + "/" for i, t in IDIOMAS.items()}, None),
               ("datos.html", {i: t["r_datos"] + "/" for i, t in IDIOMAS.items()}, None)]
    paginas += [("fotovoltaica.html", {"es": "produccion-solar/"}, None)]
    paginas += [("municipio.html", {i: m["id"] + "/" for i in IDIOMAS}, info["fichas"][m["id"]]) for m in MUNICIPIOS]
    desconocidos = set(CONFIG["en_google"]) - {m["id"] for m in MUNICIPIOS}
    if desconocidos:
        sys.exit(f"config.json: en_google tiene municipios que no existen: {', '.join(sorted(desconocidos))}")
    direcciones = []
    # La página de placas solares carga un archivo por municipio, para no descargar los 31 de golpe.
    produccion = {m["id"]: solar.prevision(m, datos["municipios"][m["id"]], info["ahora"]) for m in MUNICIPIOS}
    (SITIO / "produccion-solar").mkdir(parents=True, exist_ok=True)
    for id, dias in produccion.items():
        (SITIO / "produccion-solar" / f"{id}.json").write_text(json.dumps(dias, separators=(",", ":")), encoding="utf-8")
    solares = {"solar_municipios": sorted(MUNICIPIOS, key=lambda m: m["nombre"]), "solar_inicial": "santa-cruz-de-tenerife", "solar_datos": produccion["santa-cruz-de-tenerife"],
               "inclinaciones": solar.INCLINACIONES, "perdidas": round(solar.PERDIDAS * 100)}
    for plantilla, rutas, ficha in paginas:
        en_google = ficha["id"] in CONFIG["en_google"] if ficha else plantilla in ("portada.html", "comparar.html") or plantilla == "fotovoltaica.html" and CONFIG["fotovoltaica_en_google"]
        completas = {i: IDIOMAS[i]["prefijo"] + r for i, r in rutas.items()}
        for i in rutas:
            t = IDIOMAS[i]

            def num(v, dec=1, i=i):
                s = f"{v:.{dec}f}"
                return s if i == "en" else s.replace(".", ",")

            raiz = "../" * completas[i].count("/") or "./"
            html = env.get_template(plantilla).render(
                **info, **solares, t=t, i=i, idiomas=IDIOMAS, completas=completas, ruta=completas[i], raiz=raiz, url=URL, web=CONFIG["nombre"],
                f=ficha, tambien=TAMBIEN, en_google=en_google, isla=isla, num=num, escala=escala, indice="" if URL else "index.html",
                cuando=t["hoy"] if info["es_hoy"] else t["manana"])
            destino = SITIO / completas[i] / "index.html"
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_text(html, encoding="utf-8")
        direcciones.append((completas, en_google))

    # Archivo con el que Search Console comprueba que la web es nuestra. No hay que quitarlo.
    verificacion = CONFIG["verificacion_google"]
    if verificacion:
        (SITIO / verificacion).write_text(f"google-site-verification: {verificacion}", encoding="utf-8")

    if URL:
        def entrada(c, i):
            alt = "".join(f'<xhtml:link rel="alternate" hreflang="{j}" href="{URL}/{r}"/>' for j, r in c.items())
            return f"<url><loc>{URL}/{c[i]}</loc>{alt}</url>"
        cuerpo = "\n".join(entrada(c, i) for c, visible in direcciones if visible for i in c)
        (SITIO / "sitemap.xml").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
            f'xmlns:xhtml="http://www.w3.org/1999/xhtml">\n{cuerpo}\n</urlset>\n', encoding="utf-8")
        (SITIO / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {URL}/sitemap.xml\n")
    print(f"{sum(len(c) for c, _ in direcciones)} páginas. Predicción de AEMET del {info['elaborado']:%d/%m/%Y %H:%M}. Mejor costa: {info['mejor']['nombre']}.")


if __name__ == "__main__":
    main()
