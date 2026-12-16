FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /service
RUN groupadd --system app && useradd --system --gid app --home /service app
RUN mkdir -p /var/lib/smartcampus/candidate-documents && \
    chown -R app:app /var/lib/smartcampus
COPY pyproject.toml ./
COPY app ./app
COPY migrations ./migrations
COPY alembic.ini ./
RUN pip install --no-cache-dir . && mkdir -p /service/storage/documents && chown -R app:app /service
USER app
EXPOSE 8000
CMD ["sh", "-c", "python -m alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]
