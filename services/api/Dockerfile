FROM python:3.14.11-slim AS build
RUN python -m venv /venv
COPY requirements.txt .
RUN /venv/bin/pip install --no-cache-dir -r requirements.txt

FROM python:3.14.11-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY --from=build /venv /venv
WORKDIR /app
COPY api/ api/
USER 10001
EXPOSE 8000
CMD ["/venv/bin/uvicorn", "api.main:build", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
