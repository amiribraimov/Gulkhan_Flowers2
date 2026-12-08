
from fastapi import APIRouter, HTTPException, Depends
from typing import Literal

from common import db_execute, get_current_user


router = APIRouter()


# Каталог цветов
@router.get("/catalog")
def catalog():

    products = db_execute(
        """
        SELECT id, name, category, color, price, description
        FROM products
        WHERE available = TRUE
        """,
        fetch="all"
    )

    return [
        {
            "id": item[0],
            "name": item[1],
            "category": item[2],
            "colors": item[3].split(", ") if item[3] else [],
            "price": float(item[4]),
            "description": item[5]
        }
        for item in products
    ]


# Выбор цветка и оттенка
@router.get("/catalog/select-color")
def select_color(
    flower: Literal["Роза", "Тюльпан", "Гортензия", "Пион", "Лилия"],
    color: Literal["Белая", "Красная", "Розовая", "Голубая", "Жёлтая"]
):

    product = db_execute(
        """
        SELECT name, color
        FROM products
        WHERE name = %s AND available = TRUE
        """,
        (flower,),
        fetch="one"
    )

    if product is None:
        raise HTTPException(404, "Цветок не найден!")

    colors = product[1].split(", ") if product[1] else []

    if color not in colors:
        raise HTTPException(400, "У этого цветка нет такого оттенка!")

    return {
        "message": "Цветок и оттенок выбраны!",
        "flower": flower,
        "color": color
    }


# Просмотр букетов
@router.get("/bouquets")
def bouquets():
    return {"message": "Раздел букетов пока готовится"}


# Корзина
@router.get("/cart")
def cart(user=Depends(get_current_user)):
    return {
        "message": "Корзина пользователя",
        "user": user["name"]
    }
