
from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from repository.common import db_execute, get_current_user

router = APIRouter()
templates = Jinja2Templates(directory="templates")


# Получение состава заказа
def get_order_items(order_id):
    items = db_execute(
        """
        SELECT id, product_name, color, quantity, price, bouquet_id
        FROM order_items
        WHERE order_id = %s
        ORDER BY id
        """,
        (order_id,),
        fetch="all"
    )

    result = []

    for item in items:
        flowers = []

        if item[5] is not None:
            flowers = db_execute(
                """
                SELECT flower_name, color, quantity, price
                FROM bouquet_items
                WHERE bouquet_id = %s
                ORDER BY flower_name
                """,
                (item[5],),
                fetch="all"
            )

        result.append({
            "id": item[0],
            "name": item[1],
            "color": item[2],
            "quantity": item[3],
            "price": float(item[4]),
            "bouquet_id": item[5],
            "bouquet_flowers": [
                {
                    "flower_name": flower[0],
                    "color": flower[1],
                    "quantity": flower[2],
                    "price": float(flower[3])
                }
                for flower in flowers
            ]
        })

    return result


# Оформление заказа
@router.post("/orders/create")
def create_order(
    phone: str = Form(...),
    user=Depends(get_current_user)
):
    user_id = user["id"]

    normal_items = db_execute(
        """
        SELECT products.id, products.name, cart_items.color,
               cart_items.quantity, products.price
        FROM cart_items
        JOIN products ON products.id = cart_items.product_id
        WHERE cart_items.user_id = %s
          AND products.available = TRUE
        """,
        (user_id,),
        fetch="all"
    )

    ready_items = db_execute(
        """
        SELECT ready_bouquets.id, ready_bouquets.name,
               ready_bouquets.price, ready_bouquet_cart.quantity
        FROM ready_bouquet_cart
        JOIN ready_bouquets
            ON ready_bouquets.id = ready_bouquet_cart.bouquet_id
        WHERE ready_bouquet_cart.user_id = %s
        """,
        (user_id,),
        fetch="all"
    )

    custom_items = db_execute(
        """
        SELECT bouquets.id, bouquets.id, bouquets.total_price,
               custom_bouquet_cart.quantity
        FROM custom_bouquet_cart
        JOIN bouquets ON bouquets.id = custom_bouquet_cart.bouquet_id
        WHERE custom_bouquet_cart.user_id = %s
        """,
        (user_id,),
        fetch="all"
    )

    if not normal_items and not ready_items and not custom_items:
        raise HTTPException(status_code=400, detail="Корзина пуста")

    total = 0

    for item in normal_items:
        total += float(item[4]) * item[3]

    for item in ready_items:
        total += float(item[2]) * item[3]

    for item in custom_items:
        total += float(item[2]) * item[3]

    order = db_execute(
        """
        INSERT INTO orders
        (user_id, customer_name, phone, total_price, status)
        VALUES (%s, %s, %s, %s, %s)
        RETURNING id
        """,
        (user_id, user["name"], phone, total, "Новый"),
        fetch="one",
        commit=True
    )

    order_id = order[0]

    # Обычные товары
    for item in normal_items:
        db_execute(
            """
            INSERT INTO order_items
            (order_id, product_id, product_name, color, quantity, price)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (order_id, item[0], item[1], item[2], item[3], item[4]),
            commit=True
        )

    # Готовые букеты
    for item in ready_items:
        db_execute(
            """
            INSERT INTO order_items
            (order_id, product_id, product_name, color, quantity, price)
            VALUES (%s, NULL, %s, %s, %s, %s)
            """,
            (order_id, item[1], "Готовый букет", item[3], item[2]),
            commit=True
        )

    # Индивидуальные букеты
    for item in custom_items:
        bouquet_id = item[1]

        db_execute(
            """
            INSERT INTO order_items
            (order_id, product_id, product_name, color,
             quantity, price, bouquet_id)
            VALUES (%s, NULL, %s, %s, %s, %s, %s)
            """,
            (
                order_id,
                "Собранный букет №" + str(bouquet_id),
                "Индивидуальный состав",
                item[3],
                item[2],
                bouquet_id
            ),
            commit=True
        )

    # Очистка корзины
    db_execute(
        "DELETE FROM cart_items WHERE user_id = %s",
        (user_id,),
        commit=True
    )

    db_execute(
        "DELETE FROM ready_bouquet_cart WHERE user_id = %s",
        (user_id,),
        commit=True
    )

    db_execute(
        "DELETE FROM custom_bouquet_cart WHERE user_id = %s",
        (user_id,),
        commit=True
    )

    return RedirectResponse("/orders-page?success=1", status_code=303)


# Заказы клиента
@router.get("/orders-page")
def orders_page(
    request: Request,
    user=Depends(get_current_user)
):
    orders = db_execute(
        """
        SELECT id, total_price, created_at, status
        FROM orders
        WHERE user_id = %s
        ORDER BY created_at DESC
        """,
        (user["id"],),
        fetch="all"
    )

    return templates.TemplateResponse(
        request=request,
        name="interface.html",
        context={
            "request": request,
            "user": user,
            "orders": [
                {
                    "id": item[0],
                    "total_price": float(item[1]),
                    "created_at": item[2],
                    "status": item[3]
                }
                for item in orders
            ],
            "error": None,
            "message": None
        }
    )


# Подробности заказа клиента
@router.get("/orders-page/{order_id}")
def order_details(
    order_id: int,
    request: Request,
    user=Depends(get_current_user)
):
    order = db_execute(
        """
        SELECT id, customer_name, phone, total_price,
               created_at, status
        FROM orders
        WHERE id = %s AND user_id = %s
        """,
        (order_id, user["id"]),
        fetch="one"
    )

    if not order:
        raise HTTPException(status_code=404, detail="Заказ не найден")

    items = get_order_items(order_id)

    return templates.TemplateResponse(
        request=request,
        name="interface.html",
        context={
            "request": request,
            "user": user,
            "order": {
                "id": order[0],
                "customer_name": order[1],
                "phone": order[2],
                "total_price": float(order[3]),
                "created_at": order[4],
                "status": order[5]
            },
            "items": items,
            "error": None,
            "message": None
        }
    )


# Все заказы для администратора и менеджера
@router.get("/staff/orders")
def staff_orders(
    request: Request,
    user=Depends(get_current_user)
):
    if user["role"] not in ["admin", "manager"]:
        raise HTTPException(status_code=403, detail="Нет доступа")

    orders = db_execute(
        """
        SELECT id, customer_name, phone, total_price, created_at, status
        FROM orders
        ORDER BY created_at DESC
        """,
        fetch="all"
    )

    return templates.TemplateResponse(
        request=request,
        name="interface.html",
        context={
            "request": request,
            "user": user,
            "orders": [
                {
                    "id": item[0],
                    "customer_name": item[1],
                    "phone": item[2],
                    "total_price": float(item[3]),
                    "created_at": item[4],
                    "status": item[5]
                }
                for item in orders
            ],
            "error": None,
            "message": None
        }
    )


# Подробности заказа для администратора и менеджера
@router.get("/staff/orders/{order_id}")
def staff_order_details(
    order_id: int,
    request: Request,
    user=Depends(get_current_user)
):
    if user["role"] not in ["admin", "manager"]:
        raise HTTPException(status_code=403, detail="Нет доступа")

    order = db_execute(
        """
        SELECT id, customer_name, phone, total_price,
               created_at, status
        FROM orders
        WHERE id = %s
        """,
        (order_id,),
        fetch="one"
    )

    if not order:
        raise HTTPException(status_code=404, detail="Заказ не найден")

    items = get_order_items(order_id)

    return templates.TemplateResponse(
        request=request,
        name="interface.html",
        context={
            "request": request,
            "user": user,
            "order": {
                "id": order[0],
                "customer_name": order[1],
                "phone": order[2],
                "total_price": float(order[3]),
                "created_at": order[4],
                "status": order[5]
            },
            "items": items,
            "error": None,
            "message": None
        }
    )
