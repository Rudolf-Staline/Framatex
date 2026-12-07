FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates tesseract-ocr tesseract-ocr-fra tesseract-ocr-eng \
    libgl1 libglib2.0-0 && rm -rf /var/lib/apt/lists/*
RUN groupadd --gid 10001 framatex && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin framatex \
    && install -d -o framatex -g framatex -m 0700 /var/lib/framatex /home/framatex
ENV HOME=/home/framatex
WORKDIR /opt/framatex
COPY requirements.txt ./
RUN python -m pip install -r requirements.txt httpx && python -m pip check
COPY app ./app
COPY static ./static
COPY migrations ./migrations
COPY alembic.ini ./
COPY scripts ./scripts
COPY tests ./tests
USER 10001:10001
ENV FRAMATEX_DATA_DIR=/var/lib/framatex
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
