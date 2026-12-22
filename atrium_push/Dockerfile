FROM alpine:3.23

ARG BUILD_VERSION=entwicklung
ENV ATRIUM_PUSH_VERSION=${BUILD_VERSION} PYTHONDONTWRITEBYTECODE=1

RUN apk add --no-cache python3 py3-cryptography ca-certificates

COPY app /app

LABEL io.hass.type="app" io.hass.arch="aarch64|amd64" io.hass.version="${BUILD_VERSION}"

CMD ["python3", "-u", "/app/atrium_push.py"]
