FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends libglib2.0-0 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Face model files download karo (agar repo me nahi hain)
RUN python download_models.py

# Pehle tables banao, phir server chalao (Render PORT khud deta hai)
CMD ["sh", "-c", "python -c 'from app.database.init_db import init_tables; init_tables()' && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-10000} --proxy-headers --forwarded-allow-ips='*'"]
