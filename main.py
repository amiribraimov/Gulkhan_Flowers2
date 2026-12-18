
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import RedirectResponse

from repository.common import get_user_by_token, db_execute

from modules.auth import router as auth_router
from admin.admin import router as admin_router
from modules.manager import router as manager_router
from modules.catalog import router as catalog_router
from modules.bouquet_builder import router as bouquet_builder_router
from modules.cart import router as cart_router
from modules.orders import router as orders_router
from modules.ready_bouquets import router as ready_bouquets_router


app = FastAPI(title="Gulkhan Flowers")

templates = Jinja2Templates(directory="templates")

app.mount(
    "/static",
    StaticFiles(directory="static"),
    name="static"
)


# Проверка сессии
@app.middleware("http")
async def check_session(request: Request, call_next):

    token = request.cookies.get("access_token")

    user = get_user_by_token(token) if token else None

    request.state.user = user

    path = request.url.path

    protected_paths = [
        "/profile",
        "/orders-page",
        "/bouquet-builder",
        "/cart-page",
        "/staff/orders",
        "/admin",
        "/manager"
    ]

    protected = any(
        path == prefix or path.startswith(prefix + "/")
        for prefix in protected_paths
    )

    if protected and not user:
        return RedirectResponse(
            "/login-page?message=login_required",
            status_code=303
        )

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
app.include_router(ready_bouquets_router)


# Главная страница
@app.get("/")
def home(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="interface.html",
        context={
            "request": request,
            "user": request.state.user,
            "page": "home"
        }
    )


# Проверка сервера
@app.get("/test")
def test():
    return {
        "message": "Gulkhan Flowers работает!"
    }


# Проверка базы данных
@app.get("/test-db")
def test_db():
    result = db_execute(
        "SELECT 1",
        fetch="one"
    )

    return {
        "database": "connected",
        "result": result[0]
    }
