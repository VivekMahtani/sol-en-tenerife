"""Producción fotovoltaica por horas, calculada con pvlib a partir de la predicción de AEMET.

AEMET no publica radiación por municipio, así que la estimamos: radiación con cielo despejado (Ineichen)
reducida según las nubes previstas (Kasten y Czeplak, 1980). El resultado son vatios de continua por kWp
instalado. La página los multiplica por la potencia del usuario y aplica el inversor con su ratio DC/AC.
"""
from datetime import timedelta

import numpy as np
import pandas as pd
import pvlib

import aemet

INCLINACIONES = [0, 5, 10, 15, 20, 25, 30, 35, 45, 60, 90]
ORIENTACIONES = [0, 45, 90, 135, 180, 225, 270, 315]  # grados desde el norte: 90 este, 180 sur, 270 oeste
MONTAJES = [(0, 180)] + [(i, o) for i in INCLINACIONES if i for o in ORIENTACIONES]
GAMMA = -0.0035  # pérdida por grado de célula por encima de 25 °C, típica del silicio actual
PERDIDAS = pvlib.pvsystem.pvwatts_losses() / 100  # suciedad, sombras leves, cableado, etc.: 14 %
MINUTOS = 15

# Parte del cielo cubierta según el estado de AEMET. Los valores son estimación nuestra.
NUBES = {1: 0, 2: .25, 3: .5, 4: .7, 5: .87, 6: 1}
ESPECIALES = {17: .9, 81: .4, 82: .9, 83: .8}  # nubes altas, niebla, bruma y calima: transmisión directa


def transmision(codigo):
    """Radiación que llega respecto a un cielo despejado, de 0 a 1."""
    if codigo in ESPECIALES:
        return ESPECIALES[codigo]
    decena, unidad = divmod(codigo, 10)
    k = 1 - .75 * NUBES[unidad] ** 3.4
    return k * {1: 1, 5: .7, 6: .7}.get(decena, .85)  # con lluvia, nieve o tormenta las nubes son más densas


def continua(lat, lon, horas):
    """Vatios de continua por kWp de cada hora y montaje, con el cielo previsto y con cielo despejado.

    'horas' es una lista de (inicio, código de cielo, temperatura, viento en km/h). Devuelve dos matrices [montaje, hora].
    """
    n = 60 // MINUTOS
    t = pd.DatetimeIndex([h[0] + timedelta(minutes=MINUTOS * (j + .5)) for h in horas for j in range(n)]).tz_convert("UTC")
    lugar = pvlib.location.Location(lat, lon, altitude=pvlib.location.lookup_altitude(lat, lon))
    sol = lugar.get_solarposition(t)
    ghi0 = lugar.get_clearsky(t, solar_position=sol)["ghi"].to_numpy()
    cenit, acimut = sol["apparent_zenith"].to_numpy(), sol["azimuth"].to_numpy()
    k = np.repeat([transmision(h[1]) for h in horas], n)
    aire, viento = np.repeat([h[2] for h in horas], n), np.repeat([h[3] / 3.6 for h in horas], n)
    extra = pvlib.irradiance.get_extra_radiation(t).to_numpy()

    def potencia(ghi):
        partes = pvlib.irradiance.erbs(ghi, sol["zenith"].to_numpy(), t)
        dni, dhi = np.nan_to_num(partes["dni"]), np.nan_to_num(partes["dhi"])
        filas = []
        for inclinacion, orientacion in MONTAJES:
            plano = pvlib.irradiance.get_total_irradiance(inclinacion, orientacion, cenit, acimut, dni, ghi, dhi, dni_extra=extra, model="haydavies")
            aoi = pvlib.irradiance.aoi(inclinacion, orientacion, cenit, acimut)
            directa = np.nan_to_num(plano["poa_direct"])
            util = directa * pvlib.iam.physical(aoi) + np.nan_to_num(plano["poa_diffuse"])
            celula = pvlib.temperature.faiman(directa + np.nan_to_num(plano["poa_diffuse"]), aire, viento)
            w = pvlib.pvsystem.pvwatts_dc(util, celula, 1000, GAMMA) * (1 - PERDIDAS)
            filas.append(np.clip(w, 0, None).reshape(-1, n).mean(axis=1))
        return np.array(filas)

    return potencia(ghi0 * k), potencia(ghi0)


def prevision(m, datos, ahora):
    """Hoy (horas que quedan) y mañana, listos para la página. Omite el día si AEMET no da casi todas sus horas."""
    por_t = {h["t"]: h for h in datos["horas"]}
    salida = []
    for salto in (0, 1):
        fecha = ahora.date() + timedelta(days=salto)
        alba, ocaso = aemet.sol_del_dia(fecha)
        horas = [h for h in range(alba.hour, ocaso.hour + 1) if salto or h >= ahora.hour]
        filas = [(h, por_t.get(f"{fecha}T{h:02d}")) for h in horas]
        buenas = [(h, f) for h, f in filas if f and f["cielo"] in aemet.CIELO and f["viento"] is not None]
        if not horas or len(buenas) < .8 * len(horas):
            continue
        # Una hora suelta sin dato toma el de la hora más cercana.
        completas = [min(buenas, key=lambda b: abs(b[0] - h))[1] for h in horas]
        inicio = alba.replace(minute=0, second=0, microsecond=0)
        previsto, despejado = continua(m["lat"], m["lon"], [
            (inicio + timedelta(hours=h - alba.hour), f["cielo"], f["temp"], f["viento"]) for h, f in zip(horas, completas)])
        salida.append({"fecha": str(fecha), "horas": horas, "cielo": [aemet.CIELO[f["cielo"]][0] for f in completas],
                       "w": {f"{i}-{o}": [round(x) for x in p] for (i, o), p in zip(MONTAJES, previsto)},
                       "d": {f"{i}-{o}": [round(x) for x in p] for (i, o), p in zip(MONTAJES, despejado)}})
    return salida
