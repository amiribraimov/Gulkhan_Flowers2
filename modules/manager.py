
from typing import Literal

from fastapi import APIRouter, Depends, Request, HTTPException, Form
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from repository.common import db_execute, require_roles

router = APIRouter()
templates = Jinja2Templates(directory="templates")


# Главная панель менеджера
@router.get("/manager")
def manager_panel(
    request: Request,
    user=Depends(require_roles("manager"))
):
    orders = db_execute("""
        SELECT id, customer_name, phone, total_price, created_at, status
        FROM orders
        ORDER BY created_at DESC
    """, fetch="all")

    products = db_execute("""
        SELECT id, name, category, color, price, available
        FROM products
        ORDER BY id
    """, fetch="all")

    users = db_execute("""
        SELECT id, name, login, is_banned
        FROM users
        WHERE role = 'customer'
        ORDER BY id
    """, fetch="all")

    orders_list = [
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

    products_list = [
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

    users_list = [
        {
            "id": item[0],
            "name": item[1],
            "login": item[2],
            "is_banned": item[3]
        }
        for item in users
    ]

    return templates.TemplateResponse(
        request=request,
        name="manager.html",
        context={
            "user": user,
            "orders": orders_list,
            "products": products_list,
            "users": users_list
        }
    )


# Изменение цены товара
@router.post("/manager/change-price-page/{product_id}")
def change_price_page(
    product_id: int,
    price: float = Form(...),
    user=Depends(require_roles("manager"))
):
    if price <= 0:
        raise HTTPException(400, "Цена должна быть больше нуля!")

    db_execute("""
        UPDATE products
        SET price = %s
        WHERE id = %s
    """, (price, product_id), commit=True)

    return RedirectResponse("/manager#products", status_code=303)


# Изменение доступности товара
@router.post("/manager/change-availability-page/{product_id}")
def change_availability_page(
    product_id: int,
    available: bool = Form(...),
    user=Depends(require_roles("manager"))
):
    db_execute("""
        UPDATE products
        SET available = %s
        WHERE id = %s
    """, (available, product_id), commit=True)

    return RedirectResponse("/manager#products", status_code=303)


# Изменение статуса заказа
@router.post("/manager/change-order-status-page/{order_id}")
def change_order_status_page(
    order_id: int,
    status: Literal[
        "Новый",
        "В обработке",
        "В доставке",
        "Выполнен",
        "Отменён"
    ] = Form(...),
    user=Depends(require_roles("manager"))
):
    db_execute("""
        UPDATE orders
        SET status = %s
        WHERE id = %s
    """, (status, order_id), commit=True)

    return RedirectResponse("/manager#orders", status_code=303)


# Блокировка клиента
@router.post("/manager/ban-user-page/{user_id}")
def ban_user_page(
    user_id: int,
    user=Depends(require_roles("manager"))
):
    db_execute("""
        UPDATE users
        SET is_banned = TRUE
        WHERE id = %s AND role = 'customer'
    """, (user_id,), commit=True)

    return RedirectResponse("/manager#users", status_code=303)


# Разблокировка клиента
@router.post("/manager/unban-user-page/{user_id}")
def unban_user_page(
    user_id: int,
    user=Depends(require_roles("manager"))
):
    db_execute("""
        UPDATE users
        SET is_banned = FALSE
        WHERE id = %s AND role = 'customer'
    """, (user_id,), commit=True)

    return RedirectResponse("/manager#users", status_code=303)
