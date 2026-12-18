from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from repository.database import get_connection

security = HTTPBearer(auto_error=False)
active_users = {}


def db_execute(query, params=(), fetch=None, commit=False):
    connection = get_connection()
    cursor = None

    try:
        cursor = connection.cursor()
        cursor.execute(query, params)

        result = None
        if fetch == "one":
            result = cursor.fetchone()
        elif fetch == "all":
            result = cursor.fetchall()
        elif fetch == "rowcount":
            result = cursor.rowcount

        if commit:
            connection.commit()

        return result

    except Exception:
        connection.rollback()
        raise
    finally:
        if cursor:
            cursor.close()
        connection.close()


def get_user_by_token(token):
    if not token:
        return None

    user_id = active_users.get(token)
    if not user_id:
        return None

    user = db_execute(
        "SELECT id, name, login, role, is_banned FROM users WHERE id = %s",
        (user_id,),
        fetch="one",
    )
    if not user or user[4]:
        active_users.pop(token, None)
        return None

    return {
        "id": user[0],
        "name": user[1],
        "login": user[2],
        "role": user[3],
        "token": token,
    }


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security),
):
    token = credentials.credentials if credentials else request.cookies.get("access_token")
    user = get_user_by_token(token)

    if not user:
        raise HTTPException(status_code=401, detail="Сначала войдите в аккаунт!")

    return user


def require_roles(*roles):
    def check_role(user=Depends(get_current_user)):
        if user["role"] not in roles:
            raise HTTPException(status_code=403, detail="У вас нет доступа!")
        return user

    return check_role