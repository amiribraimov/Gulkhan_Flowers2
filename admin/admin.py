
from fastapi import APIRouter, HTTPException, Depends
from typing import Literal

from repository.common import db_execute, require_roles


router = APIRouter()


# Главная страница администратора
@router.get("/admin")
def admin(user=Depends(require_roles("admin"))):

    return {"message": "Панель администратора"}


# Просмотр пользователей
@router.get("/admin/users")
def users(user=Depends(require_roles("admin"))):

    users_list = db_execute(
        """
        SELECT id, name, login, role
        FROM users
        """,
        fetch="all"
    )

    return [
        {
            "id": item[0],
            "name": item[1],
            "login": item[2],
            "role": item[3]
        }
        for item in users_list
    ]


# Изменение роли пользователя
@router.put("/admin/change-role")
def change_role(
    login: str,
    new_role: Literal["admin", "manager", "customer"],
    user=Depends(require_roles("admin"))
):

    target = db_execute(
        "SELECT id FROM users WHERE login = %s",
        (login,),
        fetch="one"
    )

    if target is None:
        raise HTTPException(404, "Пользователь не найден!")

    if login == user["login"]:
        raise HTTPException(400, "Нельзя менять собственную роль!")

    db_execute(
        """
        UPDATE users
        SET role = %s
        WHERE login = %s
        """,
        (new_role, login),
        commit=True
    )

    return {"message": "Роль успешно изменена!"}


# Просмотр товаров
@router.get("/admin/products")
def admin_products(user=Depends(require_roles("admin"))):

    products = db_execute(
        """
        SELECT id, name, category, color, price, description
        FROM products
        """,
        fetch="all"
    )

    return [
        {
            "id": item[0],
            "name": item[1],
            "category": item[2],
            "color": item[3],
            "price": float(item[4]),
            "description": item[5]
        }
        for item in products
    ]


# Добавление товара
@router.post("/admin/add-product")
def add_product(
    name: str,
    category: str,
    color: str,
    price: float,
    description: str,
    user=Depends(require_roles("admin"))
):

    if price <= 0:
        raise HTTPException(400, "Цена должна быть больше нуля!")

    db_execute(
        """
        INSERT INTO products
        (name, category, color, price, description)
        VALUES (%s, %s, %s, %s, %s)
        """,
        (name, category, color, price, description),
        commit=True
    )

    return {"message": "Товар добавлен!"}


# Редактирование товара
@router.put("/admin/edit-product/{product_id}")
def edit_product(
    product_id: int,
    name: str,
    category: str,
    color: str,
    price: float,
    description: str,
    user=Depends(require_roles("admin"))
):

    if price <= 0:
        raise HTTPException(400, "Цена должна быть больше нуля!")

    product = db_execute(
        "SELECT id FROM products WHERE id = %s",
        (product_id,),
        fetch="one"
    )

    if product is None:
        raise HTTPException(404, "Товар не найден!")

    db_execute(
        """
        UPDATE products
        SET name = %s,
            category = %s,
            color = %s,
            price = %s,
            description = %s
        WHERE id = %s
        """,
        (name, category, color, price, description, product_id),
        commit=True
    )

    return {"message": "Товар обновлён!"}


# Удаление товара
@router.delete("/admin/delete-product/{product_id}")
def delete_product(
    product_id: int,
    user=Depends(require_roles("admin"))
):

    product = db_execute(
        "SELECT id FROM products WHERE id = %s",
        (product_id,),
        fetch="one"
    )

    if product is None:
        raise HTTPException(404, "Товар не найден!")

    db_execute(
        "DELETE FROM products WHERE id = %s",
        (product_id,),
        commit=True
    )

    return {"message": "Товар удалён!"}
