FROM python:3.15-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# Chaque service cron de Railway remplace cette commande (voir deploiement/configurer_railway.py).
CMD ["python", "-m", "veille.taches", "quotidien"]
