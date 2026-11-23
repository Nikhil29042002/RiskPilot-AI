FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /srv/riskpilot
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu \
    && pip install -r requirements.txt
COPY app app
COPY data data
COPY migrations migrations
COPY alembic.ini dashboard.py ./
RUN useradd --create-home --uid 10001 riskpilot && mkdir /model-cache && chown riskpilot /model-cache
USER riskpilot
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
