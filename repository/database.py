import psycopg2

# Подключение к базе данных
def get_connection():
    return psycopg2.connect(
        host="localhost",
        database="gulkhan_flowers",
        user="postgres",
        password="amirggg2",
        port="5432"
    )