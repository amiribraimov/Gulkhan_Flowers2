
from fastapi import APIRouter, HTTPException, Depends
from typing import Literal

from common import db_execute, require_roles


router = APIRouter()


# Просмотр пользователей
@router.get("/super-admin/users")
def users(user=Depends(require_roles("super_admin"))):

    result = db_execute(
        "SELECT id, name, login, role FROM users",
        fetch="all"
    )

    return [
        {
            "id": item[0],
            "name": item[1],
            "login": item[2],
            "role": item[3]
        }
        for item in result
    ]


# Изменение роли пользователя
@router.put("/super-admin/change-role")
def change_role(
    login: str,
    new_role: Literal["admin", "manager", "customer"],
    user=Depends(require_roles("super_admin"))
):

    target = db_execute(
        "SELECT id, role FROM users WHERE login = %s",
        (login,),
        fetch="one"
    )

    if target is None:
        raise HTTPException(404, "Пользователь не найден!")

    if target[1] == "super_admin":
        raise HTTPException(400, "Нельзя менять роль супер-администратора!")

    db_execute(
        "UPDATE users SET role = %s WHERE login = %s",
        (new_role, login),
        commit=True
    )

    return {
        "message": "Роль успешно изменена!",
        "login": login,
        "new_role": new_role
    }
