
from fastapi import APIRouter, HTTPException, Depends, Request, Form
from fastapi.templating import Jinja2Templates
from fastapi.responses import RedirectResponse

from repository.common import db_execute, get_current_user
from repository.database import get_connection

router = APIRouter()
templates = Jinja2Templates(directory="templates")


# Разделение цветов
def get_colors(value):
    return [
        color.strip()
        for color in value.split(",")
        if color.strip()
    ] if value else []


# Получение товаров
def get_products():
    products = db_execute(
        """
        SELECT id, name, color, price, image, description
        FROM products
        WHERE available = TRUE
        ORDER BY name
        """,
        fetch="all"
    ) or []

    return [
        {
            "id": p[0],
            "name": p[1],
            "colors": get_colors(p[2]),
            "price": float(p[3]),
            "image": p[4],
            "description": p[5]
        }
        for p in products
    ]


# Страница конструктора
@router.get("/bouquet-builder")
def get_flowers(request: Request, user=Depends(get_current_user)):
    cart = db_execute(
        """
        SELECT bouquet_cart.id,
               products.name,
               bouquet_cart.color,
               bouquet_cart.quantity,
               products.price,
               products.image
        FROM bouquet_cart
        JOIN products ON products.id = bouquet_cart.product_id
        WHERE bouquet_cart.user_id = %s
        ORDER BY bouquet_cart.id
        """,
        (user["id"],),
        fetch="all"
    ) or []

    items = []
    total_price = 0

    for item in cart:
        item_total = float(item[4]) * item[3]
        total_price += item_total

        items.append({
            "id": item[0],
            "name": item[1],
            "flower": item[1],
            "color": item[2],
            "quantity": item[3],
            "price": float(item[4]),
            "total_price": item_total,
            "image": item[5]
        })

    return templates.TemplateResponse(
        request=request,
        name="interface.html",
        context={
            "request": request,
            "user": user,
            "current_user": user,
            "products": get_products(),
            "items": items,
            "bouquet_items": items,
            "total_price": total_price,
            "error": None,
            "message": None
        }
    )


# Добавление цветка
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

    selected_color = next(
        (
            item for item in get_colors(product[1])
            if item.casefold() == color.strip().casefold()
        ),
        None
    )

    if selected_color is None:
        raise HTTPException(400, "Такого оттенка нет в наличии!")

    existing = db_execute(
        """
        SELECT id
        FROM bouquet_cart
        WHERE user_id = %s
          AND product_id = %s
          AND color = %s
        """,
        (user["id"], product_id, selected_color),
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
            (user["id"], product_id, selected_color, quantity),
            commit=True
        )

    return RedirectResponse("/bouquet-builder", status_code=303)


# Удаление цветка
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

    return RedirectResponse("/bouquet-builder", status_code=303)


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

    return RedirectResponse("/bouquet-builder", status_code=303)


# Добавление собранного букета в корзину
@router.post("/bouquet-builder/add-to-cart")
def add_bouquet_to_cart(user=Depends(get_current_user)):
    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            SELECT products.name,
                   bouquet_cart.color,
                   bouquet_cart.quantity,
                   products.price,
                   products.id
            FROM bouquet_cart
            JOIN products ON products.id = bouquet_cart.product_id
            WHERE bouquet_cart.user_id = %s
              AND products.available = TRUE
            ORDER BY bouquet_cart.id
            """,
            (user["id"],)
        )

        items = cursor.fetchall()

        if not items:
            raise HTTPException(
                400,
                "Сначала соберите букет!"
            )

        total_price = sum(
            float(item[3]) * item[2]
            for item in items
        )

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
                (product_id, color, quantity, price, bouquet_id)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (
                    item[4],
                    item[1],
                    item[2],
                    item[3],
                    bouquet_id
                )
            )

        cursor.execute(
            """
            INSERT INTO custom_bouquet_cart
            (user_id, bouquet_id, quantity)
            VALUES (%s, %s, 1)
            """,
            (user["id"], bouquet_id)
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
            "/cart-page",
            status_code=303
        )

    except HTTPException:
        connection.rollback()
        raise

    except Exception as e:
        connection.rollback()
        print("Ошибка создания букета:", e)

        raise HTTPException(
            500,
            "Ошибка добавления букета в корзину!"
        )

    finally:
        connection.close()


# Мои сохранённые букеты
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
    ) or []

    result = []

    for bouquet in bouquets:
        flowers = db_execute(
            """
            SELECT products.name,
                   bouquet_items.color,
                   bouquet_items.quantity,
                   bouquet_items.price
            FROM bouquet_items
            JOIN products ON products.id = bouquet_items.product_id
            WHERE bouquet_items.bouquet_id = %s
            ORDER BY bouquet_items.id
            """,
            (bouquet[0],),
            fetch="all"
        ) or []

        result.append({
            "bouquet_id": bouquet[0],
            "total_price": float(bouquet[1]),
            "created_at": bouquet[2],
            "flowers": [
                {
                    "name": f[0],
                    "flower": f[0],
                    "color": f[1],
                    "quantity": f[2],
                    "price": float(f[3])
                }
                for f in flowers
            ]
        })

    return templates.TemplateResponse(
        request=request,
        name="interface.html",
        context={
            "request": request,
            "user": user,
            "current_user": user,
            "bouquets": result,
            "error": None,
            "message": None
        }
    )
