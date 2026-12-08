
from fastapi import APIRouter, HTTPException, Depends

from common import db_execute, require_roles


router = APIRouter()


# Главная страница администратора
@router.get("/admin")
def admin(user=Depends(require_roles("admin", "super_admin"))):
    return {"message": "Панель администратора"}


# Просмотр товаров
@router.get("/admin/products")
def admin_products(user=Depends(require_roles("admin", "super_admin"))):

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
    user=Depends(require_roles("admin", "super_admin"))
):

    db_execute(
        """
        INSERT INTO products (name, category, color, price, description)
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
    user=Depends(require_roles("admin", "super_admin"))
):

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
        SET name = %s, category = %s, color = %s,
            price = %s, description = %s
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
    user=Depends(require_roles("admin", "super_admin"))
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
