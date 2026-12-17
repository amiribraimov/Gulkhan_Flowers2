from fastapi import APIRouter, HTTPException, Depends, Request, Form
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from repository.common import db_execute, get_current_user
from repository.database import get_connection

router = APIRouter()
templates = Jinja2Templates(directory="templates")


class OrderData(BaseModel):
    phone: str


# Оформление заказа из общей корзины
@router.post("/orders/create")
def create_order(data: OrderData, user=Depends(get_current_user)):
    if not data.phone.strip():
        raise HTTPException(400, "Введите номер телефона!")

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            SELECT cart_items.product_id, cart_items.quantity,
                   products.price, cart_items.color
            FROM cart_items
            JOIN products ON cart_items.product_id = products.id
            WHERE cart_items.user_id = %s AND products.available = TRUE
        """, (user["id"],))
        items = cursor.fetchall()

        cursor.execute("""
            SELECT ready_bouquet_cart.bouquet_id,
                   ready_bouquet_cart.quantity, ready_bouquets.price
            FROM ready_bouquet_cart
            JOIN ready_bouquets
                ON ready_bouquet_cart.bouquet_id = ready_bouquets.id
            WHERE ready_bouquet_cart.user_id = %s
            AND ready_bouquets.available = TRUE
        """, (user["id"],))
        ready_bouquets = cursor.fetchall()

        if not items and not ready_bouquets:
            raise HTTPException(400, "Корзина пуста!")

        total_price = sum(float(item[2]) * item[1] for item in items)
        total_price += sum(
            float(item[2]) * item[1] for item in ready_bouquets
        )

        cursor.execute("""
            INSERT INTO orders
            (user_id, customer_name, phone, total_price, status)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING id
        """, (
            user["id"], user["name"], data.phone, total_price, "Новый"
        ))
        order_id = cursor.fetchone()[0]

        for item in items:
            cursor.execute("""
                INSERT INTO order_items
                (order_id, product_id, quantity, price, color)
                VALUES (%s, %s, %s, %s, %s)
            """, (order_id, item[0], item[1], item[2], item[3]))

        for item in ready_bouquets:
            cursor.execute("""
                INSERT INTO order_ready_bouquets
                (order_id, bouquet_id, quantity, price)
                VALUES (%s, %s, %s, %s)
            """, (order_id, item[0], item[1], item[2]))

        cursor.execute(
            "DELETE FROM cart_items WHERE user_id = %s",
            (user["id"],)
        )
        cursor.execute(
            "DELETE FROM ready_bouquet_cart WHERE user_id = %s",
            (user["id"],)
        )

        connection.commit()

        return {
            "message": "Заказ успешно оформлен!",
            "order_id": order_id,
            "total_price": total_price,
            "phone": data.phone,
            "status": "Новый"
        }

    except HTTPException:
        connection.rollback()
        raise

    except Exception as e:
        connection.rollback()
        print("Ошибка оформления заказа:", e)
        raise HTTPException(500, "Ошибка оформления заказа!")

    finally:
        connection.close()


# Покупка сохранённого букета
@router.post("/orders/bouquet/{bouquet_id}")
def buy_bouquet(
    bouquet_id: int,
    data: OrderData,
    user=Depends(get_current_user)
):
    if not data.phone.strip():
        raise HTTPException(400, "Введите номер телефона!")

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            SELECT id, total_price
            FROM bouquets
            WHERE id = %s AND user_id = %s
        """, (bouquet_id, user["id"]))
        bouquet = cursor.fetchone()

        if bouquet is None:
            raise HTTPException(404, "Букет не найден!")

        cursor.execute("""
            SELECT id FROM bouquet_items
            WHERE bouquet_id = %s
        """, (bouquet_id,))
        flowers = cursor.fetchall()

        if not flowers:
            raise HTTPException(400, "Букет пустой!")

        total_price = float(bouquet[1])

        cursor.execute("""
            INSERT INTO orders
            (user_id, customer_name, phone, total_price, status)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING id
        """, (
            user["id"], user["name"], data.phone, total_price, "Новый"
        ))
        order_id = cursor.fetchone()[0]

        cursor.execute("""
            INSERT INTO order_bouquets
            (order_id, bouquet_id, quantity, price)
            VALUES (%s, %s, %s, %s)
        """, (order_id, bouquet_id, 1, total_price))

        connection.commit()

        return {
            "message": "Букет успешно заказан!",
            "order_id": order_id,
            "bouquet_id": bouquet_id,
            "total_price": total_price,
            "phone": data.phone,
            "status": "Новый"
        }

    except HTTPException:
        connection.rollback()
        raise

    except Exception as e:
        connection.rollback()
        print("Ошибка покупки букета:", e)
        raise HTTPException(500, "Ошибка покупки букета!")

    finally:
        connection.close()


# Просмотр своих заказов
@router.get("/orders/my")
def get_my_orders(user=Depends(get_current_user)):
    orders = db_execute("""
        SELECT id, customer_name, phone, total_price, created_at, status
        FROM orders
        WHERE user_id = %s
        ORDER BY id DESC
    """, (user["id"],), fetch="all")

    return [
        {
            "order_id": item[0],
            "customer_name": item[1],
            "phone": item[2],
            "total_price": float(item[3]),
            "created_at": item[4],
            "status": item[5]
        }
        for item in orders
    ]


# Подробности заказа
@router.get("/orders/{order_id}")
def get_order_details(order_id: int, user=Depends(get_current_user)):
    order = db_execute("""
        SELECT id, customer_name, phone, total_price, created_at, status
        FROM orders
        WHERE id = %s AND user_id = %s
    """, (order_id, user["id"]), fetch="one")

    if order is None:
        raise HTTPException(404, "Заказ не найден!")

    products = db_execute("""
        SELECT products.name, order_items.color,
               order_items.quantity, order_items.price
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

    ready_bouquets = db_execute("""
        SELECT ready_bouquets.name,
               order_ready_bouquets.quantity,
               order_ready_bouquets.price
        FROM order_ready_bouquets
        JOIN ready_bouquets
            ON order_ready_bouquets.bouquet_id = ready_bouquets.id
        WHERE order_ready_bouquets.order_id = %s
    """, (order_id,), fetch="all")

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
                "color": item[1],
                "quantity": item[2],
                "price": float(item[3])
            }
            for item in products
        ],
        "bouquets": bouquet_details,
        "ready_bouquets": [
            {
                "name": item[0],
                "quantity": item[1],
                "price": float(item[2])
            }
            for item in ready_bouquets
        ]
    }


# Оформление заказа через HTML
@router.post("/orders/create-page")
def create_order_page(
    phone: str = Form(...),
    user=Depends(get_current_user)
):
    create_order(OrderData(phone=phone), user)
    return RedirectResponse("/orders-page", status_code=303)


# Страница своих заказов
@router.get("/orders-page")
def orders_page(request: Request, user=Depends(get_current_user)):
    return templates.TemplateResponse(
        request=request,
        name="interface.html",
        context={"orders": get_my_orders(user)}
    )


# Страница подробностей заказа
@router.get("/orders-page/{order_id}")
def order_details_page(
    order_id: int,
    request: Request,
    user=Depends(get_current_user)
):
    return templates.TemplateResponse(
        request=request,
        name="interface.html",
        context={"order": get_order_details(order_id, user)}
    )