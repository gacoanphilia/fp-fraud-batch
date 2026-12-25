# ==============================================================================
# IMAGE DASHBOARD STREAMLIT (membaca PostgreSQL fraud_warehouse)
# ==============================================================================
FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Kode juga di-mount dari docker-compose (../app/streamlit:/app), jadi edit langsung terbaca.
COPY . .

EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health')"
CMD ["streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.port=8501"]
