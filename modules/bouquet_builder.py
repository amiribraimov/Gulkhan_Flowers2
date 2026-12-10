
from fastapi import APIRouter, HTTPException, Depends
from typing import Literal

from repository.common import db_execute, get_current_user


router = APIRouter()


# Получение цветов для конструктора
@router.get("/bouquet-builder")
def bouquet_builder(user=Depends(get_current_user)):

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
            "colors": item[2].split(", ") if item[2] else [],
            "price": float(item[3])
        }
        for item in products
    ]


# Получение оттенков выбранного цветка
@router.get("/bouquet-builder/colors")
def get_flower_colors(
    flower: Literal["Роза", "Тюльпан", "Гортензия", "Пион", "Лилия"]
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

    return {
        "flower": flower,
        "colors": product[0].split(", ") if product[0] else []
    }


# Добавление цветка в композицию
@router.post("/bouquet-builder/add")
def add_flower(
    flower: Literal["Роза", "Тюльпан", "Гортензия", "Пион", "Лилия"],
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

    colors = product[2].split(", ") if product[2] else []

    if color not in colors:
        raise HTTPException(400, "У этого цветка нет такого оттенка!")

    return {
        "message": "Цветок добавлен в композицию!",
        "flower": product[1],
        "color": color,
        "quantity": quantity,
        "price": float(product[3]),
        "total_price": float(product[3]) * quantity
    }
