
from fastapi import FastAPI, Request
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles

from repository.common import db_execute, active_users

from modules.auth import router as auth_router
from admin.admin import router as admin_router
from modules.manager import router as manager_router
from modules.catalog import router as catalog_router
from modules.bouquet_builder import router as bouquet_builder_router
from modules.cart import router as cart_router
from modules.orders import router as orders_router

app = FastAPI(title="Gulkhan Flowers")

templates = Jinja2Templates(directory="templates")

app.mount("/static", StaticFiles(directory="static"), name="static")


# Получение пользователя для отображения меню
@app.middleware("http")
async def user_middleware(request: Request, call_next):
    request.state.user = None

    token = request.cookies.get("access_token")

    if token and token in active_users:
        user_id = active_users[token]

        user = db_execute(
            """
            SELECT id, name, login, role, is_banned
            FROM users
            WHERE id = %s
            """,
            (user_id,),
            fetch="one"
        )

        if user and not user[4]:
            request.state.user = {
                "id": user[0],
                "name": user[1],
                "login": user[2],
                "role": user[3]
            }

    response = await call_next(request)
    return response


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
    result = db_execute(
        "SELECT 1",
        fetch="one"
    )

    return {"database": result[0]}


# Проверка сервера
@app.get("/health")
def health():
    return {"message": "Gulkhan Flowers работает!"}
