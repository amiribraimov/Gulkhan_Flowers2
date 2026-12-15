
from typing import Literal

from fastapi import APIRouter, HTTPException, Depends

from repository.common import db_execute, require_roles

router = APIRouter()


# Главная страница менеджера
@router.get("/manager")
def manager_panel(user=Depends(require_roles("manager"))):
    return {
        "message": "Панель менеджера",
        "user": user["name"]
    }


# Список товаров
@router.get("/manager/products")
def get_products(user=Depends(require_roles("manager"))):
    products = db_execute("""
        SELECT id, name, category, color, price, available
        FROM products
        ORDER BY id
    """, fetch="all")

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
    price: float,
    user=Depends(require_roles("manager"))
):
    if price <= 0:
        raise HTTPException(400, "Цена должна быть больше нуля!")

    product = db_execute("""
        SELECT id FROM products WHERE id = %s
    """, (product_id,), fetch="one")

    if product is None:
        raise HTTPException(404, "Товар не найден!")

    db_execute("""
        UPDATE products SET price = %s WHERE id = %s
    """, (price, product_id), commit=True)

    return {"message": "Цена изменена!"}


# Изменение наличия товара
@router.put("/manager/change-availability/{product_id}")
def change_availability(
    product_id: int,
    available: bool,
    user=Depends(require_roles("manager"))
):
    product = db_execute("""
        SELECT id FROM products WHERE id = %s
    """, (product_id,), fetch="one")

    if product is None:
        raise HTTPException(404, "Товар не найден!")

    db_execute("""
        UPDATE products
        SET available = %s
        WHERE id = %s
    """, (available, product_id), commit=True)

    return {"message": "Наличие товара изменено!"}


# Список заказов
@router.get("/manager/orders")
def get_orders(user=Depends(require_roles("manager"))):
    orders = db_execute("""
        SELECT id, customer_name, phone,
               total_price, created_at, status
        FROM orders
        ORDER BY id DESC
    """, fetch="all")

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


# Подробности заказа
@router.get("/manager/orders/{order_id}")
def get_order_details(
    order_id: int,
    user=Depends(require_roles("manager"))
):
    order = db_execute("""
        SELECT id, customer_name, phone,
               total_price, created_at, status
        FROM orders
        WHERE id = %s
    """, (order_id,), fetch="one")

    if order is None:
        raise HTTPException(404, "Заказ не найден!")

    products = db_execute("""
        SELECT products.name,
               order_items.quantity,
               order_items.price
        FROM order_items
        JOIN products ON order_items.product_id = products.id
        WHERE order_items.order_id = %s
    """, (order_id,), fetch="all")

    bouquets = db_execute("""
        SELECT bouquet_id, quantity, price
        FROM order_bouquets
        WHERE order_id = %s
    """, (order_id,), fetch="all")

    bouquet_details = []

    for bouquet in bouquets:
        flowers = db_execute("""
            SELECT flower_name, color, quantity, price
            FROM bouquet_items
            WHERE bouquet_id = %s
        """, (bouquet[0],), fetch="all")

        bouquet_details.append({
            "bouquet_id": bouquet[0],
            "quantity": bouquet[1],
            "price": float(bouquet[2]),
            "flowers": [
                {
                    "name": flower[0],
                    "color": flower[1],
                    "quantity": flower[2],
                    "price": float(flower[3])
                }
                for flower in flowers
            ]
        })

    return {
        "order_id": order[0],
        "customer_name": order[1],
        "phone": order[2],
        "total_price": float(order[3]),
        "created_at": order[4],
        "status": order[5],
        "products": [
            {
                "name": item[0],
                "quantity": item[1],
                "price": float(item[2])
            }
            for item in products
        ],
        "bouquets": bouquet_details
    }


# Изменение статуса заказа
@router.put("/manager/change-order-status/{order_id}")
def change_order_status(
    order_id: int,
    status: Literal[
        "Новый",
        "В обработке",
        "В доставке",
        "Выполнен",
        "Отменён"
    ],
    user=Depends(require_roles("manager"))
):
    order = db_execute("""
        SELECT id FROM orders WHERE id = %s
    """, (order_id,), fetch="one")

    if order is None:
        raise HTTPException(404, "Заказ не найден!")

    db_execute("""
        UPDATE orders
        SET status = %s
        WHERE id = %s
    """, (status, order_id), commit=True)

    return {
        "message": "Статус заказа изменён!",
        "order_id": order_id,
        "status": status
    }
