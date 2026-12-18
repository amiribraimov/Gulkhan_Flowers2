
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

        if fetch == "one":
            return cursor.fetchone()

        if fetch == "all":
            return cursor.fetchall()

        if fetch == "rowcount":
            return cursor.rowcount

        if commit:
            connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


# Получение пользователя по токену
def get_user_by_token(token):
    if not token:
        return None

    user_id = active_users.get(token)

    if not user_id:
        return None

    user = db_execute(
        """
        SELECT id, name, login, role
        FROM users
        WHERE id = %s
        """,
        (user_id,),
        fetch="one"
    )

    if not user:
        active_users.pop(token, None)
        return None

    return {
        "id": user[0],
        "name": user[1],
        "login": user[2],
        "role": user[3],
        "token": token
    }


# Проверка авторизации
def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security)
):
    token = credentials.credentials if credentials else None

    if not token:
        token = request.cookies.get("access_token")

    user = get_user_by_token(token)

    if not user:
        raise HTTPException(
            status_code=401,
            detail="Сначала войдите в аккаунт!"
        )

    return user


# Проверка роли
def require_roles(*roles):
    def check_role(user=Depends(get_current_user)):
        if user["role"] not in roles:
            raise HTTPException(
                status_code=403,
                detail="У вас нет доступа!"
            )

        return user

    return check_role
