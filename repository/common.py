from fastapi import HTTPException, Depends, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from repository.database import get_connection

security = HTTPBearer(auto_error=False)
active_users = {}


# Выполнение SQL-запросов
def db_execute(query, params=(), fetch=None, commit=False):
    connection = get_connection()

    try:
        cursor = connection.cursor()
        cursor.execute(query, params)

        if commit:
            connection.commit()

        if fetch == "one":
            return cursor.fetchone()

        if fetch == "all":
            return cursor.fetchall()

        if fetch == "rowcount":
            return cursor.rowcount

    finally:
        connection.close()


# Проверка пользователя
def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security)
):
    token = credentials.credentials if credentials else None

    if token is None:
        token = request.cookies.get("access_token")

    if token is None:
        raise HTTPException(401, "Для продолжения войдите в аккаунт!")

    if token not in active_users:
        raise HTTPException(
            401,
            "Сессия завершена. Войдите в аккаунт повторно!"
        )

    user = db_execute(
        """
        SELECT id, name, login, role, is_banned
        FROM users
        WHERE id = %s
        """,
        (active_users[token],),
        fetch="one"
    )

    if user is None:
        del active_users[token]
        raise HTTPException(
            401,
            "Пользователь не найден. Войдите повторно!"
        )

    if user[4]:
        del active_users[token]
        raise HTTPException(403, "Ваш аккаунт заблокирован!")

    return {
        "id": user[0],
        "name": user[1],
        "login": user[2],
        "role": user[3],
        "token": token
    }


# Проверка роли пользователя
def require_roles(*roles):
    def check_role(user=Depends(get_current_user)):
        if user["role"] not in roles:
            raise HTTPException(403, "У вас нет доступа!")
        return user

    return check_role