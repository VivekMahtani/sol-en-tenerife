// Convierte los vatios de continua por kWp (calculados con pvlib) en energía de alterna para la instalación del usuario.
const ETA_NOMINAL = 0.96, ETA_REFERENCIA = 0.9637;

// Mismo modelo que pvlib.inverter.pvwatts. Potencias en kW.
function alterna(dc, inversor) {
  if (dc <= 0) return 0;
  const limite = inversor / ETA_NOMINAL, z = dc / limite;
  const eta = ETA_NOMINAL / ETA_REFERENCIA * (-0.0162 * z - 0.0059 / z + 0.9858);
  return Math.max(0, Math.min(eta * dc, inversor));
}

if (typeof document !== 'undefined') {
  const $ = id => document.getElementById(id), form = $('campos'), CLAVE = 'fotovoltaica';
  const num = (v, d = 1) => v.toLocaleString('es-ES', {minimumFractionDigits: d, maximumFractionDigits: d});
  const kwh = v => num(v, v < 100 ? 1 : 0) + '<small> kWh</small>';
  const datos = {[ID_INICIAL]: INICIAL};
  const CIELO = {despejado: 'Despejado', poco: 'Poco nuboso', altas: 'Nubes altas', intervalos: 'Intervalos nubosos', nuboso: 'Nuboso', muy: 'Muy nuboso', cubierto: 'Cubierto', lluvia: 'Lluvia', nieve: 'Nieve', tormenta: 'Tormenta', niebla: 'Niebla', bruma: 'Bruma', calima: 'Calima'};
  let elegido = null;

  const canarias = salto => new Intl.DateTimeFormat('en-CA', {timeZone: 'Atlantic/Canary'}).format(Date.now() + salto * 864e5);
  const horaCanaria = () => +new Intl.DateTimeFormat('en-GB', {timeZone: 'Atlantic/Canary', hour: '2-digit', hourCycle: 'h23'}).format(Date.now());
  const nombreDia = f => f === canarias(0) ? 'Hoy' : f === canarias(1) ? 'Mañana'
    : new Date(f + 'T12:00Z').toLocaleDateString('es-ES', {weekday: 'long', day: 'numeric', timeZone: 'UTC'}).replace(/^./, c => c.toUpperCase());

  function pintar(municipio) {
    const kwp = +form.kwp.value, ratio = +form.ratio.value;
    if (!form.kwp.validity.valid || !form.ratio.validity.valid) {
      $('inversor').textContent = 'Revisa la potencia (de 0,1 a 10.000 kWp) y el ratio (de 0,5 a 3).';
      return;
    }
    const inversor = kwp / ratio, montaje = form.i.value === '0' ? '0-180' : form.i.value + '-' + form.o.value;
    form.o.disabled = form.i.value === '0';
    $('inversor').textContent = `Equivale a un inversor de ${num(inversor)} kW.`;

    // Quita las horas que ya han pasado desde que se generó la página.
    const dias = municipio.map(d => {
      const n = d.fecha === canarias(0) ? d.horas.filter(h => h < horaCanaria()).length : 0;
      return {fecha: d.fecha, horas: d.horas.slice(n), cielo: d.cielo.slice(n), w: d.w[montaje].slice(n), d: d.d[montaje].slice(n)};
    }).filter(d => d.horas.length);
    if (!dias.length) { $('cuando').textContent = 'Ahora mismo no hay predicción para este municipio.'; return; }
    const dia = dias.find(d => d.fecha === elegido) || dias[dias.length - 1];
    $('dias').replaceChildren(...dias.map(d => {
      const b = document.createElement('button');
      b.type = 'button'; b.textContent = nombreDia(d.fecha); b.setAttribute('aria-pressed', d === dia);
      b.onclick = () => { elegido = d.fecha; pintar(municipio); $('dias').querySelector('[aria-pressed=true]').focus(); };
      return b;
    }));

    const ac = dia.w.map(w => alterna(w / 1000 * kwp, inversor)), suma = a => a.reduce((x, y) => x + y, 0);
    const total = suma(ac), claro = suma(dia.d.map(w => alterna(w / 1000 * kwp, inversor)));
    // Lo que el inversor convertiría sin su tope de potencia, menos el tope.
    const recorte = suma(dia.w.map(w => Math.max(0, w / 1000 * kwp * ETA_NOMINAL - inversor)));
    const nombre = form.m.selectedOptions[0].text, parcial = dia.fecha === canarias(0) && dia.horas[0] > 8;
    $('total').innerHTML = `${num(total, total < 100 ? 1 : 0)}<small> kWh</small>`;
    $('cuando').textContent = `${nombreDia(dia.fecha)} en ${nombre}`;
    $('frente').textContent = parcial ? `Desde las ${dia.horas[0]} h hasta que se ponga el sol` : 'Energía en alterna prevista en todo el día';
    $('despejado').innerHTML = kwh(claro);
    $('recorte').innerHTML = kwh(recorte);

    const maximo = Math.max(...ac), punta = ac.indexOf(maximo);
    $('punta').textContent = `${dia.horas[punta]}–${dia.horas[punta] + 1} h`;
    $('punta-nota').textContent = `${num(maximo, 2)} kWh en una hora`;
    let mejor = 0;
    for (let k = 1; k + 3 <= ac.length; k++) if (suma(ac.slice(k, k + 3)) > suma(ac.slice(mejor, mejor + 3))) mejor = k;
    const fin = Math.min(mejor + 3, ac.length);
    $('mejores').textContent = `De ${dia.horas[mejor]} a ${dia.horas[fin - 1] + 1} h`;

    const detalle = k => { $('detalle').textContent = `De ${dia.horas[k]} a ${dia.horas[k] + 1} h: ${num(ac[k], 2)} kWh, ${CIELO[dia.cielo[k]].toLowerCase()}`; };
    $('barras').replaceChildren(...ac.map((v, k) => {
      const b = document.createElement('button');
      b.type = 'button'; b.setAttribute('aria-label', `De ${dia.horas[k]} a ${dia.horas[k] + 1} horas, ${num(v, 2)} kWh`);
      b.innerHTML = `<b>${k === punta ? num(v) : ''}</b><i style="height:${maximo ? v / maximo * 175 : 0}px"></i><span>${dia.horas[k]}</span>`;
      b.onpointerenter = b.onfocus = b.onclick = () => detalle(k);
      return b;
    }));
    detalle(punta);
    $('tabla').replaceChildren(...ac.map((v, k) => {
      const f = document.createElement('tr');
      for (const t of [`${dia.horas[k]}–${dia.horas[k] + 1} h`, CIELO[dia.cielo[k]], num(v, 2) + ' kWh']) f.appendChild(document.createElement('td')).textContent = t;
      return f;
    }));
  }

  async function actualizar() {
    const id = form.m.value;
    try { localStorage.setItem(CLAVE, JSON.stringify(Object.fromEntries(['m', 'kwp', 'ratio', 'i', 'o'].map(k => [k, form[k].value])))); } catch {}
    if (!datos[id]) {
      try {
        const r = await fetch(id + '.json');
        if (!r.ok) throw new Error(r.status);
        datos[id] = await r.json();
      } catch {
        if (form.m.value === id) $('cuando').textContent = 'No se ha podido cargar este municipio. Prueba otra vez.';
        return;
      }
    }
    if (form.m.value === id) pintar(datos[id]);
  }

  try {
    const g = JSON.parse(localStorage.getItem(CLAVE)) || {};
    for (const k of Object.keys(g)) {
      const antes = form[k].value;
      form[k].value = g[k];
      if (!form[k].value || !form[k].validity.valid) form[k].value = antes;
    }
  } catch {}
  form.addEventListener('input', actualizar);
  form.addEventListener('submit', e => e.preventDefault());
  actualizar();
}
if (typeof module !== 'undefined') module.exports = {alterna};
