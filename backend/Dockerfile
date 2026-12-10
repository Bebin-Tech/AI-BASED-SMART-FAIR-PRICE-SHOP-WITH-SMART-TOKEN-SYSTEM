FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN useradd --create-home service
RUN install -d -m 0750 -o service -g service /var/lib/fair-price-models
COPY app ./app
COPY alembic.ini .
COPY migrations ./migrations
USER service
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--ws-max-size", "4096"]
