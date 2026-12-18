import re
from decimal import Decimal

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from repository.common import db_execute, get_current_user, require_roles
from repository.database import get_connection

router = APIRouter()
templates = Jinja2Templates(directory="templates")


def render_orders(request: Request, page: str, user, **extra):
    context = {"request": request, "page": page, "user": user, "error": None, "message": None}
    context.update(extra)
    return templates.TemplateResponse(request=request, name="interface.html", context=context)


def get_bouquet_flowers(bouquet_id: int):
    rows = db_execute(
        """
        SELECT COALESCE(products.name, bouquet_items.flower_name, 'Цветок'),
               bouquet_items.color, bouquet_items.quantity, bouquet_items.price
        FROM bouquet_items
        LEFT JOIN products ON products.id = bouquet_items.product_id
        WHERE bouquet_items.bouquet_id = %s
        ORDER BY bouquet_items.id
        """,
        (bouquet_id,),
        fetch="all",
    ) or []

    return [
        {"flower_name": r[0], "color": r[1], "quantity": r[2], "price": float(r[3])}
        for r in rows
    ]


def get_order_items(order_id: int):
    rows = db_execute(
        "SELECT id, product_name, color, quantity, price, bouquet_id FROM order_items WHERE order_id = %s ORDER BY id",
        (order_id,),
        fetch="all",
    ) or []

    return [
        {
            "id": r[0],
            "name": r[1] or "Товар",
            "color": r[2] or "",
            "quantity": r[3],
            "price": float(r[4]),
            "bouquet_id": r[5],
            "bouquet_flowers": get_bouquet_flowers(r[5]) if r[5] else [],
        }
        for r in rows
    ]


def format_order(row):
    return {
        "id": row[0],
        "customer_name": row[1],
        "phone": row[2],
        "total_price": float(row[3]),
        "created_at": row[4],
        "status": row[5],
    }


@router.post("/orders/create")
def create_order(phone: str = Form(...), user=Depends(get_current_user)):
    cleaned_phone = phone.strip()
    digits = len(re.sub(r"\D", "", cleaned_phone))
    if digits < 10 or digits > 15:
        raise HTTPException(400, "Укажите корректный номер телефона (от 10 до 15 цифр)")

    user_id = user["id"]
    conn = get_connection()
    cursor = None

    try:
        cursor = conn.cursor()

        cursor.execute(
            """
            SELECT products.id, products.name, cart_items.color, cart_items.quantity, products.price
            FROM cart_items
            JOIN products ON products.id = cart_items.product_id
            WHERE cart_items.user_id = %s AND products.available = TRUE
            """,
            (user_id,),
        )
        normal_items = cursor.fetchall()

        cursor.execute(
            """
            SELECT ready_bouquets.id, ready_bouquets.name, ready_bouquets.price, ready_bouquet_cart.quantity
            FROM ready_bouquet_cart
            JOIN ready_bouquets ON ready_bouquets.id = ready_bouquet_cart.bouquet_id
            WHERE ready_bouquet_cart.user_id = %s AND ready_bouquets.available = TRUE
            """,
            (user_id,),
        )
        ready_items = cursor.fetchall()

        cursor.execute(
            """
            SELECT bouquets.id, bouquets.total_price, custom_bouquet_cart.quantity
            FROM custom_bouquet_cart
            JOIN bouquets ON bouquets.id = custom_bouquet_cart.bouquet_id
            WHERE custom_bouquet_cart.user_id = %s
            """,
            (user_id,),
        )
        custom_items = cursor.fetchall()

        if not normal_items and not ready_items and not custom_items:
            raise HTTPException(400, "Корзина пуста или товары недоступны")

        total = Decimal("0.00")
        for item in normal_items:
            total += Decimal(str(item[4])) * item[3]
        for item in ready_items:
            total += Decimal(str(item[2])) * item[3]
        for item in custom_items:
            total += Decimal(str(item[1])) * item[2]

        cursor.execute(
            "INSERT INTO orders (user_id, customer_name, phone, total_price, status) VALUES (%s, %s, %s, %s, 'Новый') RETURNING id",
            (user_id, user["name"], cleaned_phone, total),
        )
        order_id = cursor.fetchone()[0]

        for item in normal_items:
            cursor.execute(
                "INSERT INTO order_items (order_id, product_id, product_name, color, quantity, price) VALUES (%s, %s, %s, %s, %s, %s)",
                (order_id, item[0], item[1], item[2], item[3], item[4]),
            )

        for item in ready_items:
            cursor.execute(
                "INSERT INTO order_items (order_id, product_id, product_name, color, quantity, price) VALUES (%s, NULL, %s, 'Готовый букет', %s, %s)",
                (order_id, item[1], item[3], item[2]),
            )

        for item in custom_items:
            cursor.execute(
                "INSERT INTO order_items (order_id, product_id, product_name, color, quantity, price, bouquet_id) VALUES (%s, NULL, %s, 'Индивидуальный состав', %s, %s, %s)",
                (order_id, f"Собранный букет №{item[0]}", item[2], item[1], item[0]),
            )

        cursor.execute(
            "DELETE FROM cart_items WHERE user_id = %s AND product_id IN (SELECT id FROM products WHERE available = TRUE)",
            (user_id,),
        )
        cursor.execute(
            "DELETE FROM ready_bouquet_cart WHERE user_id = %s AND bouquet_id IN (SELECT id FROM ready_bouquets WHERE available = TRUE)",
            (user_id,),
        )
        cursor.execute("DELETE FROM custom_bouquet_cart WHERE user_id = %s", (user_id,))

        conn.commit()
        return RedirectResponse("/orders-page?success=1", status_code=303)

    except HTTPException:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        raise HTTPException(500, "Ошибка при оформлении заказа")
    finally:
        if cursor:
            cursor.close()
        conn.close()


@router.get("/orders-page")
def orders_page(request: Request, user=Depends(get_current_user)):
    rows = db_execute(
        "SELECT id, total_price, created_at, status FROM orders WHERE user_id = %s ORDER BY created_at DESC",
        (user["id"],),
        fetch="all",
    ) or []

    orders = [
        {"id": r[0], "total_price": float(r[1]), "created_at": r[2], "status": r[3]}
        for r in rows
    ]
    return render_orders(request, "orders", user, orders=orders)


@router.get("/orders-page/{order_id}")
def order_details(order_id: int, request: Request, user=Depends(get_current_user)):
    row = db_execute(
        "SELECT id, customer_name, phone, total_price, created_at, status FROM orders WHERE id = %s AND user_id = %s",
        (order_id, user["id"]),
        fetch="one",
    )
    if not row:
        raise HTTPException(404, "Заказ не найден")

    return render_orders(request, "order_details", user, order=format_order(row), items=get_order_items(order_id))


@router.get("/staff/orders")
def staff_orders(request: Request, user=Depends(require_roles("admin", "manager"))):
    rows = db_execute(
        "SELECT id, customer_name, phone, total_price, created_at, status FROM orders ORDER BY created_at DESC",
        fetch="all",
    ) or []

    return render_orders(request, "staff_orders", user, orders=[format_order(r) for r in rows])


@router.get("/staff/orders/{order_id}")
def staff_order_details(order_id: int, request: Request, user=Depends(require_roles("admin", "manager"))):
    row = db_execute(
        "SELECT id, customer_name, phone, total_price, created_at, status FROM orders WHERE id = %s",
        (order_id,),
        fetch="one",
    )
    if not row:
        raise HTTPException(404, "Заказ не найден")

    return render_orders(request, "staff_order_details", user, order=format_order(row), items=get_order_items(order_id))