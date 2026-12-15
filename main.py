
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from repository.common import db_execute

from modules.auth import router as auth_router
from admin.admin import router as admin_router
from modules.manager import router as manager_router
from modules.catalog import router as catalog_router
from modules.bouquet_builder import router as bouquet_builder_router
from modules.cart import router as cart_router
from modules.orders import router as orders_router

app = FastAPI(title="Gulkhan Flowers")

# Подключение CSS
app.mount("/static", StaticFiles(directory="static"), name="static")

# Подключение HTML
templates = Jinja2Templates(directory="templates")


# Подключение маршрутов
app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(manager_router)
app.include_router(catalog_router)
app.include_router(bouquet_builder_router)
app.include_router(cart_router)
app.include_router(orders_router)


# Главная страница
@app.get("/")
def home(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={}
    )


# Проверка базы данных
@app.get("/test-db")
def test_db():
    result = db_execute("SELECT 1", fetch="one")

    return {
        "message": "База данных подключена!",
        "result": result[0]
    }
