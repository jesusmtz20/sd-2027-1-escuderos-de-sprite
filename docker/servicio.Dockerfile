# Imagen de cualquiera de los 5 servicios. Se construye con:
#   docker build -f docker/servicio.Dockerfile --build-arg SERVICIO=cobros .
FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/comun

COPY requirements.txt /tmp/requirements.txt
RUN pip install -r /tmp/requirements.txt

# Librería compartida (errores, cliente HTTP, autenticación, settings base)
COPY comun /comun

# Código del servicio
ARG SERVICIO
COPY servicios/${SERVICIO} /app
WORKDIR /app

EXPOSE 8000
CMD ["sh", "/comun/arrancar.sh"]
