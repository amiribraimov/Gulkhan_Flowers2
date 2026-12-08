
import psycopg2


# Подключение к базе данных
def get_connection():

    connection = psycopg2.connect(
        host="localhost",
        database="gulkhan_flowers",
        user="postgres",
        password="amirggg2",
        port="5432"
    )

    return connection
