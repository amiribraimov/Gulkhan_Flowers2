from fastapi import APIRouter, Depends

from repository.common import db_execute, get_current_user

router = APIRouter()


# Каталог доступных цветов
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
            "colors": [
                color.strip()
                for color in item[3].split(",")
            ] if item[3] else [],
            "price": float(item[4]),
            "description": item[5]
        }
        for item in products
    ]


# Корзина пользователя
@router.get("/cart")
def cart(user=Depends(get_current_user)):
    return {
        "message": "Корзина пользователя",
        "user": user["name"]
    }