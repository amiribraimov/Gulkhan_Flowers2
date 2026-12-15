
from typing import Literal

from fastapi import APIRouter, HTTPException, Depends

from repository.common import db_execute, get_current_user
from repository.database import get_connection

router = APIRouter()

FlowerName = Literal[
    "Роза",
    "Тюльпан",
    "Гортензия",
    "Пион",
    "Лилия",
    "Хризантема"
]


# Получение списка цветов
@router.get("/bouquet-builder")
def get_flowers(user=Depends(get_current_user)):
    products = db_execute(
        """
        SELECT id, name, color, price
        FROM products
        WHERE available = TRUE
        """,
        fetch="all"
    )

    return [
        {
            "id": item[0],
            "name": item[1],
            "colors": [
                color.strip()
                for color in item[2].split(",")
            ] if item[2] else [],
            "price": float(item[3])
        }
        for item in products
    ]


# Получение цветов выбранного цветка
@router.get("/bouquet-builder/colors")
def get_flower_colors(
    flower: FlowerName,
    user=Depends(get_current_user)
):
    product = db_execute(
        """
        SELECT color
        FROM products
        WHERE name = %s AND available = TRUE
        """,
        (flower,),
        fetch="one"
    )

    if product is None:
        raise HTTPException(404, "Цветок не найден!")

    colors = [
        color.strip()
        for color in product[0].split(",")
    ] if product[0] else []

    return {
        "flower": flower,
        "colors": colors
    }


# Добавление цветка в букет
@router.post("/bouquet-builder/add")
def add_flower(
    flower: FlowerName,
    color: str,
    quantity: int,
    user=Depends(get_current_user)
):
    if quantity <= 0:
        raise HTTPException(400, "Количество должно быть больше нуля!")

    product = db_execute(
        """
        SELECT id, name, color, price
        FROM products
        WHERE name = %s AND available = TRUE
        """,
        (flower,),
        fetch="one"
    )

    if product is None:
        raise HTTPException(404, "Цветок не найден!")

    colors = [
        item.strip()
        for item in product[2].split(",")
    ] if product[2] else []

    if color not in colors:
        raise HTTPException(400, "Такого цвета нет в наличии!")

    price = float(product[3])
    total_price = price * quantity

    return {
        "flower": product[1],
        "color": color,
        "quantity": quantity,
        "price": price,
        "total_price": total_price
    }


# Сохранение готового букета
@router.post("/bouquet-builder/save")
def save_bouquet(
    items: list[dict],
    user=Depends(get_current_user)
):
    if not items:
        raise HTTPException(400, "Букет пустой!")

    connection = get_connection()

    try:
        cursor = connection.cursor()
        total_price = 0
        bouquet_items = []

        for item in items:
            product_id = item.get("product_id")
            color = item.get("color")
            quantity = item.get("quantity")

            if not isinstance(product_id, int) or isinstance(product_id, bool):
                raise HTTPException(400, "Неверный ID цветка!")

            if not isinstance(color, str) or not color.strip():
                raise HTTPException(400, "Укажите цвет цветка!")

            if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
                raise HTTPException(400, "Количество должно быть больше нуля!")

            product = db_execute(
                """
                SELECT id, name, color, price
                FROM products
                WHERE id = %s AND available = TRUE
                """,
                (product_id,),
                fetch="one"
            )

            if product is None:
                raise HTTPException(404, "Цветок не найден!")

            colors = [
                item_color.strip()
                for item_color in product[2].split(",")
            ] if product[2] else []

            if color not in colors:
                raise HTTPException(400, "Такого цвета нет в наличии!")

            price = float(product[3])
            total_price += price * quantity

            bouquet_items.append((
                product[1],
                color,
                quantity,
                price
            ))

        cursor.execute(
            """
            INSERT INTO bouquets (user_id, total_price)
            VALUES (%s, %s)
            RETURNING id
            """,
            (user["id"], total_price)
        )

        bouquet_id = cursor.fetchone()[0]

        for item in bouquet_items:
            cursor.execute(
                """
                INSERT INTO bouquet_items
                (flower_name, color, quantity, price, bouquet_id)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (*item, bouquet_id)
            )

        connection.commit()

        return {
            "message": "Букет сохранён!",
            "bouquet_id": bouquet_id,
            "total_price": total_price
        }

    except HTTPException:
        connection.rollback()
        raise

    except Exception:
        connection.rollback()
        raise HTTPException(500, "Ошибка при сохранении букета!")

    finally:
        connection.close()


# Просмотр сохранённых букетов пользователя
@router.get("/bouquet-builder/my")
def get_my_bouquets(user=Depends(get_current_user)):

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
        items = db_execute(
            """
            SELECT flower_name, color, quantity, price
            FROM bouquet_items
            WHERE bouquet_id = %s
            """,
            (bouquet[0],),
            fetch="all"
        )

        flowers = []

        for item in items:
            flowers.append({
                "flower": item[0],
                "color": item[1],
                "quantity": item[2],
                "price": float(item[3]),
                "total_price": float(item[3]) * item[2]
            })

        result.append({
            "bouquet_id": bouquet[0],
            "total_price": float(bouquet[1]),
            "created_at": bouquet[2],
            "flowers": flowers
        })

    return result
