
import psycopg2

# Подключение к базе данных
DB_HOST = "localhost"
DB_NAME = "gulkhan_flowers"
DB_USER = "postgres"
DB_PASSWORD = "amirggg2"
DB_PORT = "5432"


def get_connection():
    return psycopg2.connect(
        host=DB_HOST,
        database=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD,
        port=DB_PORT
    )
