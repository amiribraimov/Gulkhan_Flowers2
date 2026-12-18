import re
from decimal import Decimal
from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from repository.common import db_execute, get_current_user, require_roles
from repository.database import get_connection

router = APIRouter()
templates = Jinja2Templates(directory="templates")


def get_bouquet_flowers(bouquet_id: int) -> list[dict]:
    """Возвращает список цветов, входящих в собранный букет."""
    rows = db_execute(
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

    return [
        {
            "flower_name": row[0],
            "color": row[1],
            "quantity": row[2],
            "price": float(row[3]),
        }
        for row in rows
    ]


def get_order_items(order_id: int) -> list[dict]:
    """Возвращает все позиции заказа и состав букетов."""
    rows = db_execute(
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
    for row in rows:
        bouquet_id = row[5]
        bouquet_flowers = get_bouquet_flowers(bouquet_id) if bouquet_id else []

        items.append(
            {
                "id": row[0],
                "name": row[1] or "Товар",
                "color": row[2] or "",
                "quantity": row[3],
                "price": float(row[4]),
                "bouquet_id": bouquet_id,
                "bouquet_flowers": bouquet_flowers,
            }
        )

    return items


@router.post("/orders/create")
def create_order(
    phone: str = Form(...),
    user=Depends(get_current_user),
):
    cleaned_phone = phone.strip()
    digits_count = len(re.sub(r"\D", "", cleaned_phone))
    if digits_count < 10 or digits_count > 15:
        raise HTTPException(
            status_code=400,
            detail="Укажите корректный номер телефона (от 10 до 15 цифр)",
        )

    user_id = user["id"]
    connection = get_connection()
    cursor = None

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            SELECT products.id, products.name, cart_items.color,
                   cart_items.quantity, products.price
            FROM cart_items
            JOIN products ON products.id = cart_items.product_id
            WHERE cart_items.user_id = %s
              AND products.available = TRUE
            """,
            (user_id,),
        )
        normal_items = cursor.fetchall()

        cursor.execute(
            """
            SELECT ready_bouquets.id, ready_bouquets.name,
                   ready_bouquets.price, ready_bouquet_cart.quantity
            FROM ready_bouquet_cart
            JOIN ready_bouquets
                ON ready_bouquets.id = ready_bouquet_cart.bouquet_id
            WHERE ready_bouquet_cart.user_id = %s
              AND ready_bouquets.available = TRUE
            """,
            (user_id,),
        )
        ready_items = cursor.fetchall()

        cursor.execute(
            """
            SELECT bouquets.id, bouquets.total_price,
                   custom_bouquet_cart.quantity
            FROM custom_bouquet_cart
            JOIN bouquets ON bouquets.id = custom_bouquet_cart.bouquet_id
            WHERE custom_bouquet_cart.user_id = %s
            """,
            (user_id,),
        )
        custom_items = cursor.fetchall()

        if not normal_items and not ready_items and not custom_items:
            raise HTTPException(
                status_code=400,
                detail="Корзина пуста или товары недоступны",
            )

        total = Decimal("0.00")
        for item in normal_items:
            total += Decimal(str(item[4])) * item[3]
        for item in ready_items:
            total += Decimal(str(item[2])) * item[3]
        for item in custom_items:
            total += Decimal(str(item[1])) * item[2]

        cursor.execute(
            """
            INSERT INTO orders
            (user_id, customer_name, phone, total_price, status)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING id
            """,
            (user_id, user["name"], cleaned_phone, total, "Новый"),
        )
        order_id = cursor.fetchone()[0]

        for item in normal_items:
            cursor.execute(
                """
                INSERT INTO order_items
                (order_id, product_id, product_name, color, quantity, price)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (order_id, item[0], item[1], item[2], item[3], item[4]),
            )

        for item in ready_items:
            cursor.execute(
                """
                INSERT INTO order_items
                (order_id, product_id, product_name, color, quantity, price)
                VALUES (%s, NULL, %s, %s, %s, %s)
                """,
                (order_id, item[1], "Готовый букет", item[3], item[2]),
            )

        for item in custom_items:
            bouquet_id = item[0]
            cursor.execute(
                """
                INSERT INTO order_items
                (order_id, product_id, product_name, color,
                 quantity, price, bouquet_id)
                VALUES (%s, NULL, %s, %s, %s, %s, %s)
                """,
                (
                    order_id,
                    f"Собранный букет №{bouquet_id}",
                    "Индивидуальный состав",
                    item[2],
                    item[1],
                    bouquet_id,
                ),
            )

        cursor.execute(
            """
            DELETE FROM cart_items
            WHERE user_id = %s
              AND product_id IN (SELECT id FROM products WHERE available = TRUE)
            """,
            (user_id,),
        )
        cursor.execute(
            """
            DELETE FROM ready_bouquet_cart
            WHERE user_id = %s
              AND bouquet_id IN (SELECT id FROM ready_bouquets WHERE available = TRUE)
            """,
            (user_id,),
        )
        cursor.execute(
            "DELETE FROM custom_bouquet_cart WHERE user_id = %s",
            (user_id,),
        )

        connection.commit()
        return RedirectResponse("/orders-page?success=1", status_code=303)

    except HTTPException:
        connection.rollback()
        raise

    except Exception:
        connection.rollback()
        raise HTTPException(status_code=500, detail="Ошибка при оформлении заказа")

    finally:
        if cursor is not None:
            cursor.close()
        connection.close()


@router.get("/orders-page")
def orders_page(
    request: Request,
    user=Depends(get_current_user),
):
    orders = db_execute(
        """
        SELECT id, total_price, created_at, status
        FROM orders
        WHERE user_id = %s
        ORDER BY created_at DESC
        """,
        (user["id"],),
        fetch="all",
    ) or []

    return templates.TemplateResponse(
        request=request,
        name="interface.html",
        context={
            "request": request,
            "page": "orders",
            "user": user,
            "orders": [
                {
                    "id": item[0],
                    "total_price": float(item[1]),
                    "created_at": item[2],
                    "status": item[3],
                }
                for item in orders
            ],
            "error": None,
            "message": None,
        },
    )


@router.get("/orders-page/{order_id}")
def order_details(
    order_id: int,
    request: Request,
    user=Depends(get_current_user),
):
    order = db_execute(
        """
        SELECT id, customer_name, phone, total_price,
               created_at, status
        FROM orders
        WHERE id = %s AND user_id = %s
        """,
        (order_id, user["id"]),
        fetch="one",
    )
    if not order:
        raise HTTPException(status_code=404, detail="Заказ не найден")

    items = get_order_items(order_id)

    return templates.TemplateResponse(
        request=request,
        name="interface.html",
        context={
            "request": request,
            "page": "order_details",
            "user": user,
            "order": {
                "id": order[0],
                "customer_name": order[1],
                "phone": order[2],
                "total_price": float(order[3]),
                "created_at": order[4],
                "status": order[5],
            },
            "items": items,
            "error": None,
            "message": None,
        },
    )


@router.get("/staff/orders")
def staff_orders(
    request: Request,
    user=Depends(require_roles("admin", "manager")),
):
    orders = db_execute(
        """
        SELECT id, customer_name, phone, total_price, created_at, status
        FROM orders
        ORDER BY created_at DESC
        """,
        fetch="all",
    ) or []

    return templates.TemplateResponse(
        request=request,
        name="interface.html",
        context={
            "request": request,
            "page": "staff_orders",
            "user": user,
            "orders": [
                {
                    "id": item[0],
                    "customer_name": item[1],
                    "phone": item[2],
                    "total_price": float(item[3]),
                    "created_at": item[4],
                    "status": item[5],
                }
                for item in orders
            ],
            "error": None,
            "message": None,
        },
    )


@router.get("/staff/orders/{order_id}")
def staff_order_details(
    order_id: int,
    request: Request,
    user=Depends(require_roles("admin", "manager")),
):
    order = db_execute(
        """
        SELECT id, customer_name, phone, total_price,
               created_at, status
        FROM orders
        WHERE id = %s
        """,
        (order_id,),
        fetch="one",
    )
    if not order:
        raise HTTPException(status_code=404, detail="Заказ не найден")

    items = get_order_items(order_id)

    return templates.TemplateResponse(
        request=request,
        name="interface.html",
        context={
            "request": request,
            "page": "staff_order_details",
            "user": user,
            "order": {
                "id": order[0],
                "customer_name": order[1],
                "phone": order[2],
                "total_price": float(order[3]),
                "created_at": order[4],
                "status": order[5],
            },
            "items": items,
            "error": None,
            "message": None,
        },
    )