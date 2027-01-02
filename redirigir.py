"""Esta web se ha mudado a https://vivekmahtani.github.io/sol-en-canarias. Crea en sitio/ una página por cada dirección antigua, que lleva a la nueva."""
import json
import shutil
from pathlib import Path

RAIZ = Path(__file__).parent
SITIO = RAIZ / "sitio"
C = json.loads((RAIZ / "direcciones.json").read_text(encoding="utf-8"))
TEXTO = {"es": ("Nos hemos mudado", "Ahora estamos en"), "en": ("We have moved", "We are now at"), "de": ("Wir sind umgezogen", "Du findest uns jetzt auf")}

shutil.rmtree(SITIO, ignore_errors=True)
for antigua, nueva in C["rutas"].items():
    idioma = antigua[:2] if antigua[:3] in ("en/", "de/") else "es"
    titulo, frase = TEXTO[idioma]
    destino = f"{C['nueva']}/{nueva}"
    (SITIO / antigua).mkdir(parents=True, exist_ok=True)
    (SITIO / antigua / "index.html").write_text(f"""<!DOCTYPE html>
<html lang="{idioma}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{titulo}: {C['nombre']}</title>
<link rel="canonical" href="{destino}">
<meta http-equiv="refresh" content="0;url={destino}">
<style>body{{margin:0;min-height:100vh;display:grid;place-content:center;text-align:center;padding:20px;background:#1559a6;color:#fff;font:18px/1.5 system-ui,sans-serif}}a{{color:#fff}}</style>
</head>
<body><main><h1>{titulo}</h1><p>{frase} <a href="{destino}">{C['nombre']}</a>.</p></main></body>
</html>
""", encoding="utf-8")
# Archivo con el que Search Console comprueba que la web es nuestra. No hay que quitarlo.
v = C["verificacion_google"]
(SITIO / v).write_text(f"google-site-verification: {v}", encoding="utf-8")
# El mapa con las direcciones antiguas ayuda a que Google descubra antes la mudanza.
urls = "".join(f"<url><loc>{C['antigua']}/{r}</loc></url>" for r in C["rutas"])
(SITIO / "sitemap.xml").write_text(f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n', encoding="utf-8")
print(len(C["rutas"]), "redirecciones")
