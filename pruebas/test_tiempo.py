import json
import shutil
import subprocess
import sys
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import pvlib

import aemet
import solar

# Fragmentos con la misma estructura que los XML de AEMET.
HORAS = """<?xml version='1.0' encoding='ISO-8859-15'?><root><elaborado>2026-12-23T17:01:10</elaborado><nombre>Güímar</nombre><prediccion>
<dia fecha="2026-12-24" orto="07:55" ocaso="18:17">
<estado_cielo periodo="07" descripcion="Despejado">11n</estado_cielo><estado_cielo periodo="19" descripcion="">  </estado_cielo>
<prob_precipitacion periodo="0612">15</prob_precipitacion><prob_precipitacion periodo="1800">40</prob_precipitacion>
<temperatura periodo="07">18</temperatura><temperatura periodo="19">16</temperatura>
<viento periodo="07"><direccion>SE</direccion><velocidad>13</velocidad></viento></dia></prediccion></root>""".encode("iso-8859-15")
DIAS = """<root><prediccion><dia fecha="2026-12-24"><prob_precipitacion periodo="00-24">10</prob_precipitacion><prob_precipitacion periodo="00-12">0</prob_precipitacion>
<estado_cielo periodo="00-24">13</estado_cielo><estado_cielo periodo="00-12">14</estado_cielo><viento periodo="00-24"><velocidad>10</velocidad></viento>
<temperatura><maxima>25</maxima><minima>16</minima></temperatura></dia>
<dia fecha="2026-12-29"><prob_precipitacion>80</prob_precipitacion><estado_cielo>44</estado_cielo><viento><velocidad>10</velocidad></viento>
<temperatura><maxima>21</maxima><minima>14</minima></temperatura></dia></prediccion></root>""".encode()
PLAYA = b"""<playa><prediccion><dia fecha="20261224"><oleaje f1="310" f2="330"/><t_agua valor1="22"/><uv_max valor1="3"/><t_maxima valor1="21"/></dia></prediccion></playa>"""


class Pruebas(unittest.TestCase):
    def test_horas(self):
        a, b = aemet.leer_horas(HORAS)
        self.assertEqual(a, {"t": "2026-12-24T07", "cielo": 11, "temp": 18, "viento": 13, "prob": 15})
        self.assertEqual((b["cielo"], b["viento"], b["prob"]), (None, None, 40))

    def test_dias(self):
        a, b = aemet.leer_dias(DIAS)
        self.assertEqual((a["cielo"], a["max"], a["min"], a["viento"], a["prob"]), (13, 25, 16, 10, 10))
        self.assertEqual((b["cielo"], b["prob"]), (44, 80))

    def test_playa(self):
        self.assertEqual(aemet.leer_playa(PLAYA), {"2026-12-24": {"olas": 330, "agua": 22, "uv": 3, "max": 21}})

    def test_salida_y_puesta(self):
        # AEMET publica 07:55 y 18:17 para Adeje ese día.
        alba, ocaso = aemet.sol_del_dia(date(2026, 12, 24))
        self.assertLess(abs(alba.hour * 60 + alba.minute - 475), 5)
        self.assertLess(abs(ocaso.hour * 60 + ocaso.minute - 1097), 5)

    def test_playa_mas_templada_que_el_pueblo(self):
        horas = [{"t": f"2026-12-24T{h:02d}", "cielo": 11, "temp": 15, "viento": 10, "prob": 0} for h in range(24)]
        m, playa = {"playa": ("x", "La Arena")}, {"2026-12-24": {"olas": 310, "agua": 22, "uv": 3, "max": 21}}
        r = aemet.resumen(m, {"horas": horas, "playa": playa}, date(2026, 12, 24))
        self.assertEqual((r["max"], r["costa"], r["plan"]), (15, 21, "playa"))
        self.assertEqual(aemet.resumen(m, {"horas": horas, "playa": {}}, date(2026, 12, 24))["plan"], "paseo")

    def test_faltan_horas(self):
        m = {"playa": None}
        self.assertIsNone(aemet.resumen(m, {"horas": [], "playa": {}}, date(2026, 12, 24)))


class PruebasSolares(unittest.TestCase):
    def dia(self, codigo, mes=1):
        inicio = datetime(2027, mes, 15, 7, tzinfo=aemet.TZ)
        previsto, _ = solar.continua(28.1, -16.7, [(inicio + timedelta(hours=k), codigo, 20, 10) for k in range(13)])
        return {montaje: fila for montaje, fila in zip(solar.MONTAJES, previsto)}

    def test_energia_razonable(self):
        # Un día despejado de enero en el sur de Tenerife: entre 4 y 6 kWh de continua por kWp a 30° sur.
        despejado = self.dia(11)
        self.assertTrue(4 < despejado[30, 180].sum() / 1000 < 6)
        self.assertGreater(despejado[30, 180].sum(), despejado[30, 0].sum())
        self.assertGreater(despejado[30, 90][:4].sum(), despejado[30, 270][:4].sum())

    def test_mas_nubes_menos_energia(self):
        e = [self.dia(c)[30, 180].sum() for c in (11, 12, 13, 14, 15, 16, 26)]
        self.assertEqual(e, sorted(e, reverse=True))

    def test_todos_los_cielos_tienen_transmision(self):
        for codigo in aemet.CIELO:
            self.assertTrue(0 < solar.transmision(codigo) <= 1)

    @unittest.skipUnless(shutil.which("node"), "hace falta Node")
    def test_inversor_igual_que_pvlib(self):
        casos = [(dc, inv) for inv in (1, 4.2, 10) for dc in (.05, .5, 2, 4.3, 4.5, 9, 12)]
        js = Path(__file__).parent.parent / "estatico" / "fotovoltaica.js"
        guion = f"const {{alterna}}=require({json.dumps(str(js))});console.log(JSON.stringify({json.dumps(casos)}.map(c=>alterna(...c))))"
        obtenido = json.loads(subprocess.run(["node", "-e", guion], capture_output=True, text=True, check=True).stdout)
        for (dc, inv), ac in zip(casos, obtenido):
            self.assertAlmostEqual(ac, max(0, float(pvlib.inverter.pvwatts(dc, inv / .96))), places=6)


if __name__ == "__main__":
    unittest.main()
