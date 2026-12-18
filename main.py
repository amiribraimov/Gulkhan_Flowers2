from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from admin.admin import router as admin_router
from modules.auth import router as auth_router
from modules.bouquet_builder import router as bouquet_builder_router
from modules.cart import router as cart_router
from modules.catalog import router as catalog_router
from modules.manager import router as manager_router
from modules.orders import router as orders_router
from modules.ready_bouquets import router as ready_bouquets_router
from repository.common import db_execute, get_user_by_token

app = FastAPI(title="Gulkhan Flowers")
templates = Jinja2Templates(directory="templates")
app.mount("/static", StaticFiles(directory="static"), name="static")

PROTECTED_PATHS = (
    "/profile",
    "/orders-page",
    "/bouquet-builder",
    "/cart-page",
    "/staff/orders",
    "/admin",
    "/manager",
)


def is_protected_path(path: str) -> bool:
    for prefix in PROTECTED_PATHS:
        if path == prefix or path.startswith(prefix + "/"):
            return True
    return False


@app.middleware("http")
async def check_session(request: Request, call_next):
    token = request.cookies.get("access_token")
    user = get_user_by_token(token) if token else None
    request.state.user = user

    if is_protected_path(request.url.path) and not user:
        return RedirectResponse("/login-page?message=login_required", status_code=303)

    return await call_next(request)


app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(manager_router)
app.include_router(catalog_router)
app.include_router(bouquet_builder_router)
app.include_router(cart_router)
app.include_router(orders_router)
app.include_router(ready_bouquets_router)


@app.get("/")
def home(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="interface.html",
        context={
            "request": request,
            "user": request.state.user,
            "page": "home",
        },
    )


@app.get("/test")
def test():
    return {"message": "Gulkhan Flowers работает!"}


@app.get("/test-db")
def test_db():
    result = db_execute("SELECT 1", fetch="one")
    return {"database": "connected", "result": result[0]}