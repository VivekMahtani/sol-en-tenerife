# Sol en Tenerife

Web estática que responde dónde hace sol en Tenerife, en sus 31 municipios, en español, inglés y alemán.

## Verla en tu ordenador

Está publicada en la dirección que aparece en `config.json`. Para abrir `sitio/index.html` con doble clic, deja antes `url` vacía y genera la web de nuevo.

Para actualizar la previsión, abre Terminal en esta carpeta:

    python3 -m venv venv
    source venv/bin/activate
    pip install -r requirements.txt
    python generar.py

`python generar.py --guardados` repite la web con la última previsión, sin internet. Hace falta Python 3.9 o posterior; el entorno antiguo de SEOMeteo usa 3.8 y no sirve.

## Qué hay en cada archivo

- `municipios.py`: los 31 municipios, su playa de referencia y su descripción.
- `textos.py`: textos de la web en los tres idiomas.
- `aemet.py`: descarga la predicción de AEMET y calcula horas de sol y consejos.
- `generar.py`: crea las páginas en `sitio/`.
- `plantillas/` y `estatico/`: diseño.
- `config.json`: nombre, dirección y archivo de verificación de Search Console. Sin dirección, la web pide a Google que no la indexe. `en_google` es la lista de municipios que se muestran a Google; el resto se puede visitar, pero no aparece en buscadores.
- `.github/workflows/publicar.yml`: actualiza y publica la web cada hora con GitHub Pages.

## Datos

La predicción por municipios y por playas sale de los ficheros XML públicos de AEMET. No hace falta token. AEMET permite reutilizarlos, también con fines comerciales, si se la cita como fuente (https://www.aemet.es/es/nota_legal).

## Límites

- Son predicciones, no mediciones de estaciones.
- Las horas de sol son una estimación propia a partir del cielo previsto por AEMET. No son un dato oficial.
- La predicción es para el municipio y puede variar entre el casco y la costa.
- No incluye calima ni la cumbre del Teide.
- La descarga desde GitHub funciona (comprobada el 31/12/2026). Si algún día AEMET bloquea esos servidores, la alternativa es el token gratuito de AEMET OpenData.
- GitHub detiene las tareas programadas de un repositorio público tras 60 días sin cambios. Hay que hacer algún cambio antes o reactivar la tarea.

La costa del mapa procede de Natural Earth (dominio público). Las letras Figtree tienen licencia SIL OFL.

## Accesibilidad

El objetivo es cumplir las WCAG 2.2, nivel AA. Al cambiar algo:

- El texto normal necesita un contraste de 4,5:1 en todo el degradado del fondo, también en su parte más clara.
- Lo que solo se ve en un icono o un color tiene que estar también en texto (clase `oculto` para lectores de pantalla).
- Todo debe poder usarse con el teclado, con el foco visible, y los botones deben medir al menos 24 × 24 píxeles.
- Comprueba las páginas con [axe](https://github.com/dequelabs/axe-core) y a 320 píxeles de ancho.
