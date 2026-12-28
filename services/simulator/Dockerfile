FROM python:3.14.11-slim AS build
RUN python -m venv /venv
COPY requirements.txt .
RUN /venv/bin/pip install --no-cache-dir -r requirements.txt

FROM python:3.14.11-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY --from=build /venv /venv
WORKDIR /app
COPY data/ data/
COPY simulator/ simulator/
USER 10001
CMD ["/venv/bin/python", "-m", "simulator.main"]
