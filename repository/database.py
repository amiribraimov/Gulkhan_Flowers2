import psycopg2

# Подключение к базе данных
def get_connection():
    return psycopg2.connect(
        host="localhost",
        database="gulkhan_flowers",
        user="postgres",
        password="YOUR_PASSWORD",
        port="5432"
    )