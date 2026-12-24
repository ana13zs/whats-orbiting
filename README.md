# What's orbiting? · Orbital Intelligence

Dashboard interactivo que muestra satélites de CelesTrak sobre una ciudad elegida y las condiciones actuales de nubosidad y día/noche de Open-Meteo. Usa Dash, Skyfield, Pandas y Plotly. Ninguna fuente requiere claves API. Los elementos orbitales se descargan en CSV/OMM, formato vigente de CelesTrak; la caché local se conserva durante dos horas y sobrevive a reinicios del proceso.

## Ejecutar en local

Requiere Python 3.10 o posterior.

```bash
python -m pip install -r requirements.txt
python app.py
```

Abre <http://127.0.0.1:8050>. La primera carga necesita conexión a internet. Los elementos orbitales se cachean durante 2 horas y Open-Meteo durante 15 minutos. El botón Actualizar recalcula las posiciones y actualiza el clima; respeta la caché orbital para no pedir de nuevo los grupos a CelesTrak antes de su siguiente actualización.

## Despliegue en Render

- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn app:server --timeout 120`

## Método y limitaciones

Skyfield propaga TLE con SGP4 y calcula azimut, elevación, distancia, altitud y velocidad para el observador. Se incluyen grupos de estaciones, Galileo, GPS y una muestra de hasta 200 satélites Starlink. La serie de elevación cubre las próximas dos horas. La aptitud visual se estima con noche y nubosidad Open-Meteo menor del 30%; no considera contaminación lumínica ni obstáculos. Los TLE pierden precisión con el tiempo.
