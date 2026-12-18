
from fastapi import APIRouter, Request, Form
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from passlib.context import CryptContext
import secrets

from repository.common import db_execute, active_users

router = APIRouter()
templates = Jinja2Templates(directory="templates")

pwd_context = CryptContext(
    schemes=["bcrypt"],
    deprecated="auto"
)


# Отображение страницы
def show_page(request, error=None, message=None):
    return templates.TemplateResponse(
        request=request,
        name="interface.html",
        context={
            "request": request,
            "user": getattr(request.state, "user", None),
            "error": error,
            "message": message
        }
    )


# Страница входа
@router.get("/login-page")
@router.get("/login")
def login_page(request: Request):

    if request.state.user:
        return RedirectResponse("/", status_code=303)

    message = None

    if request.query_params.get("message") == "login_required":
        message = "Для продолжения сначала войдите в аккаунт."

    return show_page(
        request,
        message=message
    )


# Вход
@router.post("/login-page")
@router.post("/login")
def login(
    request: Request,
    login: str = Form(...),
    password: str = Form(...)
):
    user = db_execute(
        """
        SELECT id, name, login, password, role, is_banned
        FROM users
        WHERE login = %s
        """,
        (login.strip(),),
        fetch="one"
    )

    if not user:
        return show_page(
            request,
            error="Неправильный логин или пароль."
        )

    if not pwd_context.verify(password, user[3]):
        return show_page(
            request,
            error="Неправильный логин или пароль."
        )

    if user[5]:
        return show_page(
            request,
            error="Ваш аккаунт заблокирован."
        )

    token = secrets.token_urlsafe(32)
    active_users[token] = user[0]

    response = RedirectResponse(
        "/",
        status_code=303
    )

    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        samesite="lax",
        max_age=86400,
        path="/"
    )

    return response


# Страница регистрации
@router.get("/register-page")
@router.get("/register")
def register_page(request: Request):
    return show_page(request)


# Регистрация
@router.post("/register-page")
@router.post("/register")
def register(
    request: Request,
    name: str = Form(...),
    login: str = Form(...),
    password: str = Form(...)
):
    name = name.strip()
    login = login.strip()

    if len(name) < 2:
        return show_page(
            request,
            error="Введите корректное имя."
        )

    if len(login) < 3:
        return show_page(
            request,
            error="Логин должен содержать минимум 3 символа."
        )

    if len(password) < 8:
        return show_page(
            request,
            error="Пароль должен содержать минимум 8 символов."
        )

    existing_user = db_execute(
        "SELECT id FROM users WHERE login = %s",
        (login,),
        fetch="one"
    )

    if existing_user:
        return show_page(
            request,
            error="Такой логин уже существует."
        )

    hashed_password = pwd_context.hash(password)

    user = db_execute(
        """
        INSERT INTO users (name, login, password, role)
        VALUES (%s, %s, %s, 'customer')
        RETURNING id
        """,
        (name, login, hashed_password),
        fetch="one",
        commit=True
    )

    if not user:
        return show_page(
            request,
            error="Не удалось создать аккаунт."
        )

    token = secrets.token_urlsafe(32)
    active_users[token] = user[0]

    response = RedirectResponse(
        "/",
        status_code=303
    )

    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        samesite="lax",
        max_age=86400,
        path="/"
    )

    return response


# Выход
@router.post("/logout-page")
@router.post("/logout")
def logout(request: Request):

    token = request.cookies.get("access_token")

    if token:
        active_users.pop(token, None)

    response = RedirectResponse(
        "/",
        status_code=303
    )

    response.delete_cookie(
        key="access_token",
        path="/",
        httponly=True,
        samesite="lax"
    )

    return response


# Профиль
@router.get("/profile")
def profile(request: Request):

    if not request.state.user:
        return RedirectResponse(
            "/login-page?message=login_required",
            status_code=303
        )

    return show_page(request)


# Изменение пароля
@router.post("/profile/change-password")
def change_password(
    request: Request,
    current_password: str = Form(...),
    new_password: str = Form(...),
    confirm_password: str = Form(...)
):
    user_data = request.state.user

    if not user_data:
        return RedirectResponse(
            "/login-page?message=login_required",
            status_code=303
        )

    if len(new_password) < 8:
        return show_page(
            request,
            error="Новый пароль должен содержать минимум 8 символов."
        )

    if new_password != confirm_password:
        return show_page(
            request,
            error="Пароли не совпадают."
        )

    user = db_execute(
        "SELECT password FROM users WHERE id = %s",
        (user_data["id"],),
        fetch="one"
    )

    if not user or not pwd_context.verify(current_password, user[0]):
        return show_page(
            request,
            error="Неправильный текущий пароль."
        )

    hashed_password = pwd_context.hash(new_password)

    db_execute(
        "UPDATE users SET password = %s WHERE id = %s",
        (hashed_password, user_data["id"]),
        commit=True
    )

    return RedirectResponse(
        "/profile?message=password_changed",
        status_code=303
    )


# Восстановление пароля
@router.get("/forgot-password")
def forgot_password_page(request: Request):
    return show_page(request)


@router.post("/forgot-password")
def forgot_password(
    request: Request,
    login: str = Form(...),
    new_password: str = Form(...),
    confirm_password: str = Form(...)
):
    return show_page(
        request,
        error="Для безопасного восстановления пароля обратитесь к администратору."
    )
