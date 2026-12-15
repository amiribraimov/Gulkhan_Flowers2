
from fastapi import APIRouter, HTTPException, Depends, Request, Form
from fastapi.templating import Jinja2Templates
from fastapi.responses import RedirectResponse

from repository.common import db_execute, get_current_user
from repository.database import get_connection

router = APIRouter()

templates = Jinja2Templates(directory="templates")


# Получение доступных цветов
def get_products():
    products = db_execute(
        """
        SELECT id, name, color, price
        FROM products
        WHERE available = TRUE
        ORDER BY name
        """,
        fetch="all"
    )

    result = []

    for item in products:
        result.append({
            "id": item[0],
            "name": item[1],
            "colors": [
                color.strip()
                for color in item[2].split(",")
            ] if item[2] else [],
            "price": float(item[3])
        })

    return result


# Страница конструктора
@router.get("/bouquet-builder")
def get_flowers(
    request: Request,
    flower: str = None,
    user=Depends(get_current_user)
):
    products = get_products()

    selected_flower = None

    if flower:
        for product in products:
            if product["name"] == flower:
                selected_flower = product
                break

    cart = db_execute(
        """
        SELECT bouquet_cart.id, products.name,
               bouquet_cart.color, bouquet_cart.quantity,
               products.price
        FROM bouquet_cart
        JOIN products ON products.id = bouquet_cart.product_id
        WHERE bouquet_cart.user_id = %s
        ORDER BY bouquet_cart.id
        """,
        (user["id"],),
        fetch="all"
    )

    items = []
    total_price = 0

    for item in cart:
        item_total = float(item[4]) * item[3]
        total_price += item_total

        items.append({
            "id": item[0],
            "flower": item[1],
            "color": item[2],
            "quantity": item[3],
            "price": float(item[4]),
            "total_price": item_total
        })

    return templates.TemplateResponse(
        request=request,
        name="bouquet_builder.html",
        context={
            "products": products,
            "selected_flower": selected_flower,
            "items": items,
            "total_price": total_price
        }
    )


# Добавление цветка во временный список
@router.post("/bouquet-builder/add")
def add_flower(
    product_id: int = Form(...),
    color: str = Form(...),
    quantity: int = Form(...),
    user=Depends(get_current_user)
):
    if quantity <= 0:
        raise HTTPException(400, "Количество должно быть больше нуля!")

    product = db_execute(
        """
        SELECT id, color
        FROM products
        WHERE id = %s AND available = TRUE
        """,
        (product_id,),
        fetch="one"
    )

    if product is None:
        raise HTTPException(404, "Цветок не найден!")

    colors = [
        item.strip()
        for item in product[1].split(",")
    ] if product[1] else []

    if color not in colors:
        raise HTTPException(400, "Такого цвета нет в наличии!")

    existing = db_execute(
        """
        SELECT id, quantity
        FROM bouquet_cart
        WHERE user_id = %s AND product_id = %s AND color = %s
        """,
        (user["id"], product_id, color),
        fetch="one"
    )

    if existing:
        db_execute(
            """
            UPDATE bouquet_cart
            SET quantity = quantity + %s
            WHERE id = %s
            """,
            (quantity, existing[0]),
            commit=True
        )
    else:
        db_execute(
            """
            INSERT INTO bouquet_cart
            (user_id, product_id, color, quantity)
            VALUES (%s, %s, %s, %s)
            """,
            (user["id"], product_id, color, quantity),
            commit=True
        )

    return RedirectResponse(
        url="/bouquet-builder",
        status_code=303
    )


# Удаление цветка из конструктора
@router.post("/bouquet-builder/remove/{item_id}")
def remove_flower(
    item_id: int,
    user=Depends(get_current_user)
):
    db_execute(
        """
        DELETE FROM bouquet_cart
        WHERE id = %s AND user_id = %s
        """,
        (item_id, user["id"]),
        commit=True
    )

    return RedirectResponse(
        url="/bouquet-builder",
        status_code=303
    )


# Очистка конструктора
@router.post("/bouquet-builder/clear")
def clear_bouquet(user=Depends(get_current_user)):
    db_execute(
        """
        DELETE FROM bouquet_cart
        WHERE user_id = %s
        """,
        (user["id"],),
        commit=True
    )

    return RedirectResponse(
        url="/bouquet-builder",
        status_code=303
    )


# Сохранение готового букета
@router.post("/bouquet-builder/save")
def save_bouquet(user=Depends(get_current_user)):
    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            SELECT bouquet_cart.product_id,
                   products.name,
                   bouquet_cart.color,
                   bouquet_cart.quantity,
                   products.price,
                   products.color
            FROM bouquet_cart
            JOIN products ON products.id = bouquet_cart.product_id
            WHERE bouquet_cart.user_id = %s
              AND products.available = TRUE
            """,
            (user["id"],)
        )

        items = cursor.fetchall()

        if not items:
            raise HTTPException(400, "Букет пустой!")

        total_price = 0

        for item in items:
            colors = [
                color.strip()
                for color in item[5].split(",")
            ] if item[5] else []

            if item[2] not in colors or item[3] <= 0:
                raise HTTPException(400, "Проверьте состав букета!")

            total_price += float(item[4]) * item[3]

        cursor.execute(
            """
            INSERT INTO bouquets (user_id, total_price)
            VALUES (%s, %s)
            RETURNING id
            """,
            (user["id"], total_price)
        )

        bouquet_id = cursor.fetchone()[0]

        for item in items:
            cursor.execute(
                """
                INSERT INTO bouquet_items
                (flower_name, color, quantity, price, bouquet_id)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (
                    item[1],
                    item[2],
                    item[3],
                    item[4],
                    bouquet_id
                )
            )

        cursor.execute(
            """
            DELETE FROM bouquet_cart
            WHERE user_id = %s
            """,
            (user["id"],)
        )

        connection.commit()

        return RedirectResponse(
            url="/bouquet-builder/my",
            status_code=303
        )

    except HTTPException:
        connection.rollback()
        raise

    except Exception:
        connection.rollback()
        raise HTTPException(500, "Ошибка сохранения букета!")

    finally:
        connection.close()


# Просмотр сохранённых букетов
@router.get("/bouquet-builder/my")
def get_my_bouquets(
    request: Request,
    user=Depends(get_current_user)
):
    bouquets = db_execute(
        """
        SELECT id, total_price, created_at
        FROM bouquets
        WHERE user_id = %s
        ORDER BY id DESC
        """,
        (user["id"],),
        fetch="all"
    )

    result = []

    for bouquet in bouquets:
        flowers = db_execute(
            """
            SELECT flower_name, color, quantity, price
            FROM bouquet_items
            WHERE bouquet_id = %s
            """,
            (bouquet[0],),
            fetch="all"
        )

        result.append({
            "bouquet_id": bouquet[0],
            "total_price": float(bouquet[1]),
            "created_at": bouquet[2],
            "flowers": [
                {
                    "flower": item[0],
                    "color": item[1],
                    "quantity": item[2],
                    "price": float(item[3])
                }
                for item in flowers
            ]
        })

    return templates.TemplateResponse(
        request=request,
        name="my_bouquets.html",
        context={"bouquets": result}
    )
