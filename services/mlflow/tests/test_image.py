# the server needs the PostgreSQL driver and boto3 next to MLflow, at the pinned version
def test_server_dependencies():
    import boto3  # noqa: F401
    import mlflow
    import psycopg2  # noqa: F401
    assert mlflow.__version__ == "3.19.0"
