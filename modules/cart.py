
from fastapi import APIRouter, HTTPException, Depends

from repository.common import db_execute, get_current_user

router = APIRouter()


# Добавление цветка в корзину
@router.post("/cart/add")
def add_to_cart(
    product_id: int,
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
        WHERE id = %s AND available = TRUE
        """,
        (product_id,),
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

    cart_item = db_execute(
        """
        SELECT id, quantity
        FROM cart_items
        WHERE user_id = %s AND product_id = %s AND color = %s
        """,
        (user["id"], product_id, color),
        fetch="one"
    )

    if cart_item:
        new_quantity = cart_item[1] + quantity

        db_execute(
            """
            UPDATE cart_items
            SET quantity = %s
            WHERE id = %s
            """,
            (new_quantity, cart_item[0]),
            commit=True
        )
    else:
        db_execute(
            """
            INSERT INTO cart_items (user_id, product_id, color, quantity)
            VALUES (%s, %s, %s, %s)
            """,
            (user["id"], product_id, color, quantity),
            commit=True
        )

    return {
        "message": "Цветок добавлен в корзину!",
        "flower": product[1],
        "color": color,
        "quantity": quantity,
        "price": float(product[3])
    }


# Просмотр корзины
@router.get("/cart")
def get_cart(user=Depends(get_current_user)):
    items = db_execute(
        """
        SELECT
            cart_items.id,
            products.name,
            cart_items.color,
            cart_items.quantity,
            products.price
        FROM cart_items
        JOIN products ON cart_items.product_id = products.id
        WHERE cart_items.user_id = %s
        ORDER BY cart_items.id
        """,
        (user["id"],),
        fetch="all"
    )

    cart = []
    total_price = 0

    for item in items:
        price = float(item[4])
        item_total = price * item[3]
        total_price += item_total

        cart.append({
            "cart_item_id": item[0],
            "flower": item[1],
            "color": item[2],
            "quantity": item[3],
            "price": price,
            "total_price": item_total
        })

    return {
        "items": cart,
        "total_price": total_price
    }


# Изменение количества
@router.put("/cart/{cart_item_id}")
def change_quantity(
    cart_item_id: int,
    quantity: int,
    user=Depends(get_current_user)
):
    if quantity <= 0:
        raise HTTPException(400, "Количество должно быть больше нуля!")

    result = db_execute(
        """
        UPDATE cart_items
        SET quantity = %s
        WHERE id = %s AND user_id = %s
        """,
        (quantity, cart_item_id, user["id"]),
        commit=True
    )

    if result == 0:
        raise HTTPException(404, "Товар в корзине не найден!")

    return {"message": "Количество изменено!"}


# Удаление из корзины
@router.delete("/cart/{cart_item_id}")
def delete_from_cart(
    cart_item_id: int,
    user=Depends(get_current_user)
):
    result = db_execute(
        """
        DELETE FROM cart_items
        WHERE id = %s AND user_id = %s
        """,
        (cart_item_id, user["id"]),
        commit=True
    )

    if result == 0:
        raise HTTPException(404, "Товар в корзине не найден!")

    return {"message": "Товар удалён из корзины!"}
