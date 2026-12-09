import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import URL, create_engine


def create_database_engine():
    load_dotenv(Path(__file__).with_name(".env"))

    required_keys = ("user", "password", "host", "port", "dbname")
    missing_keys = [key for key in required_keys if not os.getenv(key)]
    if missing_keys:
        raise RuntimeError(f"Missing database settings in .env: {', '.join(missing_keys)}")

    database_url = URL.create(
        drivername="postgresql+psycopg2",
        username=os.environ["user"],
        password=os.environ["password"],
        host=os.environ["host"],
        port=int(os.environ["port"]),
        database=os.environ["dbname"],
        query={"sslmode": "require"},
    )
    return create_engine(database_url, pool_pre_ping=True)
