FROM python:3.13-slim-bookworm

# Calibre's ebook-convert does the MOBI/AZW3/PDF/DOCX/TXT -> EPUB step.
# The Debian package is older than calibre.com's, but needs no extra download and converts fine.
RUN apt-get update \
 && apt-get install -y --no-install-recommends calibre tzdata \
 && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    QT_QPA_PLATFORM=offscreen \
    CALIBRE_CONFIG_DIRECTORY=/tmp/calibre-config \
    SHELF_DATA_DIR=/data

WORKDIR /srv/shelf
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

# 568 is TrueNAS's built-in "apps" user, so the dataset permissions line up
RUN useradd --uid 568 --user-group --no-create-home shelf \
 && mkdir -p /data && chown shelf:shelf /data
USER shelf

EXPOSE 8420
HEALTHCHECK --interval=60s --timeout=5s --start-period=20s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8420/healthz')"

CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8420"]
