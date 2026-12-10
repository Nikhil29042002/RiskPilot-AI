FROM python:3.12-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /srv/riskpilot
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN python -m pip install --upgrade pip 'setuptools>=84.1.0' 'filelock>=4.3.0' \
    && python -m pip install torch --index-url https://download.pytorch.org/whl/cpu \
    && pip install -r requirements.txt
RUN apt-get update && apt-get install -y --only-upgrade libc6 libc-bin openssl libssl3t64 \
    && rm -rf /var/lib/apt/lists/*
COPY app app
COPY data data
COPY migrations migrations
COPY alembic.ini dashboard.py ./
COPY .streamlit/config.toml .streamlit/config.toml
RUN useradd --create-home --uid 10001 riskpilot && mkdir /model-cache && chown riskpilot /model-cache
USER riskpilot
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
