
from fastapi import APIRouter, HTTPException, Depends
from typing import Literal

from repository.common import db_execute, require_roles


router = APIRouter()


# Главная страница менеджера
@router.get("/manager")
def manager(user=Depends(require_roles("manager"))):

    return {"message": "Панель менеджера"}


# Просмотр товаров
@router.get("/manager/products")
def manager_products(user=Depends(require_roles("manager"))):

    products = db_execute(
        """
        SELECT id, name, category, color, price, available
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
            "available": item[5]
        }
        for item in products
    ]


# Изменение цены
@router.put("/manager/change-price/{product_id}")
def change_price(
    product_id: int,
    new_price: float,
    user=Depends(require_roles("manager"))
):

    if new_price <= 0:
        raise HTTPException(400, "Цена должна быть больше нуля!")

    product = db_execute(
        "SELECT id FROM products WHERE id = %s",
        (product_id,),
        fetch="one"
    )

    if product is None:
        raise HTTPException(404, "Товар не найден!")

    db_execute(
        "UPDATE products SET price = %s WHERE id = %s",
        (new_price, product_id),
        commit=True
    )

    return {"message": "Цена изменена!"}


# Изменение доступности товара
@router.put("/manager/change-availability/{product_id}")
def change_availability(
    product_id: int,
    available: bool,
    user=Depends(require_roles("manager"))
):

    product = db_execute(
        "SELECT id FROM products WHERE id = %s",
        (product_id,),
        fetch="one"
    )

    if product is None:
        raise HTTPException(404, "Товар не найден!")

    db_execute(
        "UPDATE products SET available = %s WHERE id = %s",
        (available, product_id),
        commit=True
    )

    return {"message": "Доступность товара изменена!"}


# Просмотр заказов
@router.get("/manager/orders")
def manager_orders(user=Depends(require_roles("manager"))):

    orders = db_execute(
        """
        SELECT id, customer_name, phone, total_price, created_at, status
        FROM orders
        """,
        fetch="all"
    )

    return [
        {
            "id": item[0],
            "customer_name": item[1],
            "phone": item[2],
            "total_price": float(item[3]),
            "created_at": item[4],
            "status": item[5]
        }
        for item in orders
    ]


# Изменение статуса заказа
@router.put("/manager/change-order-status/{order_id}")
def change_order_status(
    order_id: int,
    new_status: Literal[
        "Новый",
        "В обработке",
        "В доставке",
        "Выполнен",
        "Отменён"
    ],
    user=Depends(require_roles("manager"))
):

    order = db_execute(
        "SELECT id FROM orders WHERE id = %s",
        (order_id,),
        fetch="one"
    )

    if order is None:
        raise HTTPException(404, "Заказ не найден!")

    db_execute(
        "UPDATE orders SET status = %s WHERE id = %s",
        (new_status, order_id),
        commit=True
    )

    return {"message": "Статус заказа изменён!"}
