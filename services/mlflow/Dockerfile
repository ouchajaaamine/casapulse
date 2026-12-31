FROM python:3.14.11-slim AS build
RUN python -m venv /venv
COPY requirements.txt .
# no .pyc: Trivy reads the compiled form of MLflow's Google key validator as a leaked key
RUN /venv/bin/pip install --no-cache-dir --no-compile -r requirements.txt

FROM python:3.14.11-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY --from=build /venv /venv
USER 10001
ENTRYPOINT ["/venv/bin/mlflow", "server"]
