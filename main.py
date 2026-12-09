from db import create_database_engine


def main():
    engine = create_database_engine()
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("SELECT 1")
        print("Connection successful!")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
