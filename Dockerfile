FROM python:3.12.16-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir --root-user-action=ignore -r requirements.txt

COPY servicio/ servicio/
COPY scripts/ scripts/

# El volumen de compose hereda el dueño de /datos.
RUN useradd --uid 10001 --no-create-home app && mkdir /datos && chown app /datos
USER app
ENV DB_RUTA=/datos/resultados.db

HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8080/health/live', timeout=2)"]

# Forma exec: Python es el PID 1 y recibe SIGTERM directamente.
CMD ["python", "-m", "servicio"]
