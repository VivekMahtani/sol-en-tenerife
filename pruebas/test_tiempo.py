import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import aemet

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

    def test_lista_por_horas_de_sol(self):
        from generar import por_sol
        f = lambda n, sol, viento: {"n": n, "r": {"sol": sol, "viento": viento}}
        # Más sol va antes aunque sople; con las mismas horas a la vista, gana el menos ventoso.
        lista = [f("Arona", 8.6, 16), f("Arico", 9.7, 28), f("A", 9.04, 20), f("B", 8.96, 8)]
        self.assertEqual([x["n"] for x in sorted(lista, key=por_sol)], ["Arico", "B", "A", "Arona"])

    def test_faltan_horas(self):
        m = {"playa": None}
        self.assertIsNone(aemet.resumen(m, {"horas": [], "playa": {}}, date(2026, 12, 24)))


if __name__ == "__main__":
    unittest.main()
