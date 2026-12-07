FROM docker.io/library/python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY app/requirements.txt ./requirements.txt
RUN python -m pip install --no-cache-dir -r requirements.txt

COPY app/src/ ./src/
COPY sql/ ./sql/

RUN mkdir -p /shared && chown -R 1000:1000 /app /shared
USER 1000:1000

CMD ["python", "-m", "src.init_db"]