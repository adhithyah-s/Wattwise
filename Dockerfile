# WattWise: FastAPI backend serving the built React frontend.
FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt requirements-optimizer.txt scripts/requirements-integrations.txt ./
RUN pip install --no-cache-dir -r requirements.txt -r requirements-optimizer.txt "psycopg[binary]==3.3.10" "psycopg-pool==3.3.4"
COPY backend backend
COPY frontend/dist frontend/dist
COPY scenarios scenarios
COPY config config
COPY scripts scripts
RUN useradd --create-home wattwise && mkdir -p runtime && chown wattwise runtime
USER wattwise
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
