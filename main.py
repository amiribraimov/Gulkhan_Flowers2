from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import RedirectResponse, JSONResponse
from fastapi.templating import Jinja2Templates

from modules.auth import router as auth_router
from admin.admin import router as admin_router
from modules.manager import router as manager_router
from modules.catalog import router as catalog_router
from modules.bouquet_builder import router as bouquet_builder_router
from modules.cart import router as cart_router
from modules.orders import router as orders_router
from modules.ready_bouquets import router as ready_bouquets_router

from repository.common import db_execute, active_users

app = FastAPI(title="Gulkhan Flowers")
templates = Jinja2Templates(directory="templates")


# Проверка пользователя на каждой странице
@app.middleware("http")
async def check_user(request: Request, call_next):
    request.state.user = None
    token = request.cookies.get("access_token")

    if token and token in active_users:
        user = db_execute(
            """
            SELECT id, name, login, role, is_banned
            FROM users
            WHERE id = %s
            """,
            (active_users[token],),
            fetch="one"
        )

        if user and not user[4]:
            request.state.user = {
                "id": user[0],
                "name": user[1],
                "login": user[2],
                "role": user[3]
            }
        else:
            active_users.pop(token, None)

    return await call_next(request)


# Обработка ошибок авторизации
@app.exception_handler(HTTPException)
async def auth_exception_handler(request: Request, exc: HTTPException):
    if exc.status_code == 401:
        if request.url.path not in ["/login-page", "/register-page"]:
            if "text/html" in request.headers.get("accept", ""):
                return RedirectResponse(
                    "/login-page?message=login_required",
                    status_code=303
                )

    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail}
    )


# Главная страница
@app.get("/")
def home(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="interface.html",
        context={
            "user": request.state.user,
            "error": None,
            "message": None
        }
    )


# Подключение маршрутов
app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(manager_router)
app.include_router(catalog_router)
app.include_router(bouquet_builder_router)
app.include_router(cart_router)
app.include_router(orders_router)
app.include_router(ready_bouquets_router)


# Проверка базы данных
@app.get("/test-db")
def test_db():
    return {
        "database": "connected",
        "result": db_execute("SELECT 1", fetch="one")
    }