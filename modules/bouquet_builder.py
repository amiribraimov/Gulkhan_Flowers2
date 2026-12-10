from typing import Literal

from fastapi import APIRouter, HTTPException, Depends

from repository.common import db_execute, get_current_user

router = APIRouter()

FlowerName = Literal[
    "Роза",
    "Тюльпан",
    "Гортензия",
    "Пион",
    "Лилия"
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