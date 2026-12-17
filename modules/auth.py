
from fastapi import APIRouter, Request, Form
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from passlib.context import CryptContext
import secrets

from repository.common import db_execute, active_users

router = APIRouter()
templates = Jinja2Templates(directory="templates")
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


# Общая функция отображения страницы
def show_page(request, error=None, message=None, status_code=200):
    return templates.TemplateResponse(
        request=request,
        name="interface.html",
        context={
            "user": request.state.user,
            "error": error,
            "message": message
        },
        status_code=status_code
    )


# Страница регистрации
@router.get("/register-page")
def register_page(request: Request):
    return show_page(request)


# Регистрация пользователя
@router.post("/register-page")
def register(
    request: Request,
    name: str = Form(...),
    login: str = Form(...),
    password: str = Form(...)
):
    name = name.strip()
    login = login.strip()

    if not name or not login or not password:
        error = "Заполните все поля!"
    elif len(password) < 8:
        error = "Пароль должен содержать минимум 8 символов!"
    else:
        existing_user = db_execute(
            "SELECT id FROM users WHERE login = %s",
            (login,),
            fetch="one"
        )

        if existing_user:
            error = "Такой логин уже занят!"
        else:
            db_execute(
                """
                INSERT INTO users (name, login, password, role, is_banned)
                VALUES (%s, %s, %s, 'customer', FALSE)
                """,
                (name, login, pwd_context.hash(password)),
                commit=True
            )
            return RedirectResponse("/login-page", status_code=303)

    return show_page(request, error, status_code=400)


# Страница входа
@router.get("/login-page")
def login_page(request: Request, message: str = None):
    return show_page(request, message=message)


# Вход в аккаунт
@router.post("/login-page")
def login(
    request: Request,
    login: str = Form(...),
    password: str = Form(...)
):
    user = db_execute(
        """
        SELECT id, password, is_banned, role
        FROM users WHERE login = %s
        """,
        (login.strip(),),
        fetch="one"
    )

    if user is None or not pwd_context.verify(password, user[1]):
        error = "Неверный логин или пароль!"
    elif user[2]:
        error = "Ваш аккаунт заблокирован!"
    else:
        token = secrets.token_hex(32)
        active_users[token] = user[0]

        page = "/admin" if user[3] == "admin" else (
            "/manager" if user[3] == "manager" else "/"
        )

        response = RedirectResponse(page, status_code=303)
        response.set_cookie(
            key="access_token",
            value=token,
            httponly=True,
            samesite="lax",
            max_age=604800,
            path="/"
        )
        return response

    return show_page(request, error, status_code=400)


# Выход из аккаунта
@router.post("/logout-page")
def logout(request: Request):
    token = request.cookies.get("access_token")

    if token:
        active_users.pop(token, None)

    response = RedirectResponse("/", status_code=303)
    response.delete_cookie("access_token", path="/")
    return response


# Профиль пользователя
@router.get("/profile")
def profile(request: Request):
    user = request.state.user

    if not user:
        return RedirectResponse(
            "/login-page?message=login_required",
            status_code=303
        )

    return templates.TemplateResponse(
        request=request,
        name="interface.html",
        context={
            "user": user,
            "error": None,
            "message": None
        }
    )
