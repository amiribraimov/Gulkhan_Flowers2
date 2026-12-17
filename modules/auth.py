
from fastapi import APIRouter, Request, Form, HTTPException
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from passlib.context import CryptContext
import secrets

from repository.common import db_execute, active_users

router = APIRouter()
templates = Jinja2Templates(directory="templates")

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


# Страница регистрации
@router.get("/register-page")
def register_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="register.html",
        context={}
    )


# Регистрация пользователя
@router.post("/register-page")
def register(
    name: str = Form(...),
    login: str = Form(...),
    password: str = Form(...)
):
    name = name.strip()
    login = login.strip()

    if not name or not login or not password:
        raise HTTPException(400, "Заполните все поля!")

    if len(password) < 8:
        raise HTTPException(400, "Пароль должен содержать минимум 8 символов!")

    existing_user = db_execute(
        "SELECT id FROM users WHERE login = %s",
        (login,),
        fetch="one"
    )

    if existing_user:
        raise HTTPException(400, "Такой логин уже занят!")

    hashed_password = pwd_context.hash(password)

    db_execute("""
        INSERT INTO users (name, login, password, role, is_banned)
        VALUES (%s, %s, %s, 'customer', FALSE)
    """, (name, login, hashed_password), commit=True)

    return RedirectResponse("/login-page", status_code=303)


# Страница входа
@router.get("/login-page")
def login_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={}
    )


# Вход пользователя
@router.post("/login-page")
def login(
    login: str = Form(...),
    password: str = Form(...)
):
    user = db_execute("""
        SELECT id, password, is_banned
        FROM users
        WHERE login = %s
    """, (login.strip(),), fetch="one")

    if user is None:
        raise HTTPException(400, "Неверный логин или пароль!")

    if user[2]:
        raise HTTPException(403, "Ваш аккаунт заблокирован!")

    if not pwd_context.verify(password, user[1]):
        raise HTTPException(400, "Неверный логин или пароль!")

    token = secrets.token_hex(32)
    active_users[token] = user[0]

    response = RedirectResponse("/", status_code=303)
    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        samesite="lax"
    )

    return response


# Выход пользователя
@router.post("/logout-page")
def logout(request: Request):
    token = request.cookies.get("access_token")

    if token and token in active_users:
        del active_users[token]

    response = RedirectResponse("/", status_code=303)
    response.delete_cookie("access_token")

    return response


# Профиль пользователя
@router.get("/profile")
def profile(request: Request):
    token = request.cookies.get("access_token")

    if not token or token not in active_users:
        return RedirectResponse("/login-page", status_code=303)

    user = db_execute("""
        SELECT id, name, login, role
        FROM users
        WHERE id = %s
    """, (active_users[token],), fetch="one")

    if user is None:
        return RedirectResponse("/login-page", status_code=303)

    return templates.TemplateResponse(
        request=request,
        name="profile.html",
        context={
            "user": {
                "id": user[0],
                "name": user[1],
                "login": user[2],
                "role": user[3]
            }
        }
    )
