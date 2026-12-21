FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PORT=8080
WORKDIR /app
COPY requirements.txt .
RUN python -m pip install --no-cache-dir --disable-pip-version-check -r requirements.txt gunicorn==27.0.1
COPY app ./app
EXPOSE 8080
# Guest kitchens are process-local. One threaded worker per preview instance.
CMD ["gunicorn","--bind",":8080","--workers","1","--threads","8","--timeout","180","app.web.server:app"]
