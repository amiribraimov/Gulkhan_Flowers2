
import bcrypt
import secrets

from fastapi import APIRouter, HTTPException, Depends
from common import db_execute, active_users, get_current_user


router = APIRouter()


# Регистрация
@router.post("/register")
def register(name: str, login: str, password: str):

    if not name.strip() or not login.strip() or not password:
        raise HTTPException(400, "Заполните все поля!")

    user = db_execute(
        "SELECT id FROM users WHERE login = %s",
        (login,),
        fetch="one"
    )

    if user:
        raise HTTPException(400, "Такой логин уже существует!")

    password_hash = bcrypt.hashpw(
        password.encode(),
        bcrypt.gensalt()
    ).decode()

    db_execute(
        """
        INSERT INTO users (name, login, password, role)
        VALUES (%s, %s, %s, 'customer')
        """,
        (name, login, password_hash),
        commit=True
    )

    return {"message": "Регистрация прошла успешно!", "role": "customer"}


# Вход в аккаунт
@router.post("/login")
def login(login: str, password: str):

    user = db_execute(
        "SELECT id, name, password, role FROM users WHERE login = %s",
        (login,),
        fetch="one"
    )

    if user is None:
        raise HTTPException(401, "Неправильный логин или пароль!")

    if not bcrypt.checkpw(password.encode(), user[2].encode()):
        raise HTTPException(401, "Неправильный логин или пароль!")

    token = secrets.token_hex(32)
    active_users[token] = user[0]

    panels = {
        "super_admin": "/super-admin/users",
        "admin": "/admin",
        "manager": "/manager",
        "customer": "/catalog"
    }

    return {
        "message": "Вход выполнен успешно!",
        "name": user[1],
        "role": user[3],
        "token": token,
        "panel": panels.get(user[3], "/catalog")
    }


# Выход из аккаунта
@router.post("/logout")
def logout(user=Depends(get_current_user)):
    del active_users[user["token"]]
    return {"message": "Вы вышли из аккаунта!"}


# Просмотр профиля
@router.get("/profile")
def profile(user=Depends(get_current_user)):
    return {
        "id": user["id"],
        "name": user["name"],
        "login": user["login"],
        "role": user["role"]
    }
