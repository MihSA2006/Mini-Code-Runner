# ── Base : Python slim ──
FROM python:3.11-slim

# ── Variables d'environnement ──
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DEBIAN_FRONTEND=noninteractive

# ── Installer tous les runtimes ──
RUN apt-get update && apt-get install -y --no-install-recommends \
    # C / C++
    gcc \
    g++ \
    # Java
    default-jdk \
    # Node.js
    nodejs \
    npm \
    # Outils
    curl \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# ── Dossier de travail ──
WORKDIR /app

# ── Installer dépendances Python ──
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# ── Copier le code ──
COPY app/ ./app/
COPY .env.production .env

# ── Créer le dossier tmp ──
RUN mkdir -p /root/.coderunner_tmp

# ── Exposer le port ──
EXPOSE 8080

# ── Lancer l'API ──
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]