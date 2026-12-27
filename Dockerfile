FROM python:3.12-slim
WORKDIR /srv/sakura
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home sakura
COPY app ./app
RUN mkdir -p data && chown -R sakura data app/resources
USER sakura
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
