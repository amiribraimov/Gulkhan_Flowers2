from typing import Literal

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from repository.common import db_execute, require_roles, revoke_user_sessions

router = APIRouter()
templates = Jinja2Templates(directory="templates")

ALLOWED_STATUS_TRANSITIONS = {
    "Новый": {"Новый", "В обработке", "Отменён"},
    "В обработке": {"В обработке", "В доставке", "Отменён"},
    "В доставке": {"В доставке", "Выполнен", "Отменён"},
    "Выполнен": {"Выполнен"},
    "Отменён": {"Отменён"},
}


def get_active_orders_with_items() -> list[dict]:
    """Возвращает активные заказы вместе с товарами и составом букетов."""
    rows = db_execute(
        """
        SELECT id, customer_name, phone, total_price, created_at, status
        FROM orders
        WHERE status NOT IN ('Выполнен', 'Отменён')
        ORDER BY created_at DESC
        """,
        fetch="all",
    ) or []

    orders = []
    for row in rows:
        order_id = row[0]
        orders.append(
            {
                "id": order_id,
                "customer_name": row[1],
                "phone": row[2],
                "total_price": float(row[3]),
                "created_at": row[4],
                "status": row[5],
                "items": get_items_for_order(order_id),
            }
        )
    return orders


def get_items_for_order(order_id: int) -> list[dict]:
    """Возвращает позиции заказа и цветы внутри индивидуального букета."""
    item_rows = db_execute(
        """
        SELECT id, product_name, color, quantity, price, bouquet_id
        FROM order_items
        WHERE order_id = %s
        ORDER BY id
        """,
        (order_id,),
        fetch="all",
    ) or []

    items = []
    for item in item_rows:
        bouquet_id = item[5]
        bouquet_flowers = []

        if bouquet_id is not None:
            flower_rows = db_execute(
                """
                SELECT COALESCE(products.name, bouquet_items.flower_name, 'Цветок'),
                       bouquet_items.color,
                       bouquet_items.quantity,
                       bouquet_items.price
                FROM bouquet_items
                LEFT JOIN products ON products.id = bouquet_items.product_id
                WHERE bouquet_items.bouquet_id = %s
                ORDER BY bouquet_items.id
                """,
                (bouquet_id,),
                fetch="all",
            ) or []

            for flower in flower_rows:
                bouquet_flowers.append(
                    {
                        "flower_name": flower[0],
                        "color": flower[1],
                        "quantity": flower[2],
                        "price": float(flower[3]),
                    }
                )

        items.append(
            {
                "id": item[0],
                "name": item[1] or "Товар",
                "color": item[2] or "",
                "quantity": item[3],
                "price": float(item[4]),
                "bouquet_id": bouquet_id,
                "bouquet_flowers": bouquet_flowers,
            }
        )

    return items


@router.get("/manager")
def manager_panel(
    request: Request,
    user=Depends(require_roles("manager", "admin")),
):
    orders = get_active_orders_with_items()

    products = db_execute(
        """
        SELECT id, name, category, color, price, available
        FROM products
        ORDER BY id
        """,
        fetch="all",
    ) or []

    users = db_execute(
        """
        SELECT id, name, login, is_banned
        FROM users
        WHERE role = 'customer'
        ORDER BY id
        """,
        fetch="all",
    ) or []

    return templates.TemplateResponse(
        request=request,
        name="interface.html",
        context={
            "request": request,
            "page": "manager",
            "user": user,
            "orders": orders,
            "products": [
                {
                    "id": item[0],
                    "name": item[1],
                    "category": item[2],
                    "color": item[3],
                    "price": float(item[4]),
                    "available": item[5],
                }
                for item in products
            ],
            "users": [
                {
                    "id": item[0],
                    "name": item[1],
                    "login": item[2],
                    "is_banned": item[3],
                }
                for item in users
            ],
            "error": None,
            "message": None,
        },
    )


@router.post("/manager/change-price-page/{product_id}")
def change_price_page(
    product_id: int,
    price: float = Form(...),
    user=Depends(require_roles("manager", "admin")),
):
    if price <= 0:
        raise HTTPException(status_code=400, detail="Цена должна быть больше нуля!")

    updated = db_execute(
        "UPDATE products SET price = %s WHERE id = %s",
        (price, product_id),
        commit=True,
        fetch="rowcount",
    )
    if updated == 0:
        raise HTTPException(status_code=404, detail="Товар не найден!")

    return RedirectResponse("/manager#products", status_code=303)


@router.post("/manager/change-availability-page/{product_id}")
def change_availability_page(
    product_id: int,
    available: bool = Form(...),
    user=Depends(require_roles("manager", "admin")),
):
    updated = db_execute(
        "UPDATE products SET available = %s WHERE id = %s",
        (available, product_id),
        commit=True,
        fetch="rowcount",
    )
    if updated == 0:
        raise HTTPException(status_code=404, detail="Товар не найден!")

    return RedirectResponse("/manager#products", status_code=303)


@router.post("/manager/change-order-status-page/{order_id}")
def change_order_status_page(
    order_id: int,
    status: Literal[
        "Новый", "В обработке", "В доставке", "Выполнен", "Отменён"
    ] = Form(...),
    user=Depends(require_roles("manager", "admin")),
):
    order = db_execute(
        "SELECT status FROM orders WHERE id = %s",
        (order_id,),
        fetch="one",
    )
    if order is None:
        raise HTTPException(status_code=404, detail="Заказ не найден!")

    current_status = order[0]
    allowed_next = ALLOWED_STATUS_TRANSITIONS.get(current_status, set())
    if status not in allowed_next:
        raise HTTPException(
            status_code=400,
            detail=f"Нельзя изменить статус заказа с «{current_status}» на «{status}»!",
        )

    db_execute(
        "UPDATE orders SET status = %s WHERE id = %s",
        (status, order_id),
        commit=True,
    )
    return RedirectResponse("/manager#orders", status_code=303)


@router.post("/manager/ban-user-page/{user_id}")
def ban_user_page(
    user_id: int,
    user=Depends(require_roles("manager", "admin")),
):
    updated = db_execute(
        """
        UPDATE users
        SET is_banned = TRUE
        WHERE id = %s AND role = 'customer'
        """,
        (user_id,),
        commit=True,
        fetch="rowcount",
    )
    if updated == 0:
        raise HTTPException(status_code=404, detail="Клиент не найден!")

    revoke_user_sessions(user_id)
    return RedirectResponse("/manager#users", status_code=303)


@router.post("/manager/unban-user-page/{user_id}")
def unban_user_page(
    user_id: int,
    user=Depends(require_roles("manager", "admin")),
):
    updated = db_execute(
        """
        UPDATE users
        SET is_banned = FALSE
        WHERE id = %s AND role = 'customer'
        """,
        (user_id,),
        commit=True,
        fetch="rowcount",
    )
    if updated == 0:
        raise HTTPException(status_code=404, detail="Клиент не найден!")

    return RedirectResponse("/manager#users", status_code=303)