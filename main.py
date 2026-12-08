
from fastapi import FastAPI
from common import db_execute

from auth import router as auth_router
from super_admin import router as super_admin_router
from admin import router as admin_router
from manager import router as manager_router
from catalog import router as catalog_router


# Главное приложение
app = FastAPI(title="Gulkhan Flowers")


# Подключение маршрутов
app.include_router(auth_router)
app.include_router(super_admin_router)
app.include_router(admin_router)
app.include_router(manager_router)
app.include_router(catalog_router)


# Главная страница
@app.get("/")
def home():
    return {"message": "Gulkhan Flowers работает!"}


# Проверка базы данных
@app.get("/test-db")
def test_db():
    result = db_execute("SELECT 1", fetch="one")

    return {
        "message": "База данных подключена!",
        "result": result[0]
    }
