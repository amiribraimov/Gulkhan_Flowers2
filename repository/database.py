
import psycopg2


# Подключение к базе данных
def get_connection():

    connection = psycopg2.connect(
        host="localhost",
        database="gulkhan_flowers",
        user="postgres",
        password="YOUR_PASSWORD",
        port="5432"
    )

    return connection
