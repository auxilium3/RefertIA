FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app/backend
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd --system refertia && mkdir /app/archivio && chown refertia /app/archivio
USER refertia
EXPOSE 8000
# Un solo processo: i job in background usano un blocco per paziente che vale dentro il processo.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
