
from fastapi import APIRouter, HTTPException, Depends, Request, Form
from fastapi.templating import Jinja2Templates
from fastapi.responses import RedirectResponse

from repository.common import db_execute, get_current_user

router = APIRouter()
templates = Jinja2Templates(directory="templates")


# Добавление цветка в корзину
def add_product_to_cart(product_id, color, quantity, user_id):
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
        (user_id, product_id, color),
        fetch="one"
    )

    if cart_item:
        db_execute(
            """
            UPDATE cart_items
            SET quantity = %s
            WHERE id = %s
            """,
            (cart_item[1] + quantity, cart_item[0]),
            commit=True
        )
    else:
        db_execute(
            """
            INSERT INTO cart_items (user_id, product_id, color, quantity)
            VALUES (%s, %s, %s, %s)
            """,
            (user_id, product_id, color, quantity),
            commit=True
        )

    return product


# Получение товаров корзины
def get_cart_items(user_id):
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
        (user_id,),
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

    return cart, total_price


# Добавление через API
@router.post("/cart/add")
def add_to_cart(
    product_id: int,
    color: str,
    quantity: int,
    user=Depends(get_current_user)
):
    product = add_product_to_cart(
        product_id, color, quantity, user["id"]
    )

    return {
        "message": "Цветок добавлен в корзину!",
        "flower": product[1],
        "color": color,
        "quantity": quantity,
        "price": float(product[3])
    }


# Просмотр корзины через API
@router.get("/cart")
def get_cart(user=Depends(get_current_user)):
    cart, total_price = get_cart_items(user["id"])

    return {
        "items": cart,
        "total_price": total_price
    }


# HTML-страница корзины
@router.get("/cart-page")
def cart_page(request: Request, user=Depends(get_current_user)):
    cart, total_price = get_cart_items(user["id"])

    return templates.TemplateResponse(
        request=request,
        name="cart.html",
        context={
            "items": cart,
            "total_price": total_price
        }
    )


# Добавление через HTML
@router.post("/cart-page/add")
def add_to_cart_page(
    product_id: int = Form(...),
    color: str = Form(...),
    quantity: int = Form(...),
    user=Depends(get_current_user)
):
    add_product_to_cart(
        product_id, color, quantity, user["id"]
    )

    return RedirectResponse("/cart-page", status_code=303)


# Изменение количества через API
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
        commit=True,
        fetch="rowcount"
    )

    if result == 0:
        raise HTTPException(404, "Товар в корзине не найден!")

    return {"message": "Количество изменено!"}


# Изменение количества через HTML
@router.post("/cart-page/change/{cart_item_id}")
def change_quantity_page(
    cart_item_id: int,
    quantity: int = Form(...),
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
        commit=True,
        fetch="rowcount"
    )

    if result == 0:
        raise HTTPException(404, "Товар в корзине не найден!")

    return RedirectResponse("/cart-page", status_code=303)


# Удаление через API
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
        commit=True,
        fetch="rowcount"
    )

    if result == 0:
        raise HTTPException(404, "Товар в корзине не найден!")

    return {"message": "Товар удалён из корзины!"}


# Удаление через HTML
@router.post("/cart-page/delete/{cart_item_id}")
def delete_from_cart_page(
    cart_item_id: int,
    user=Depends(get_current_user)
):
    db_execute(
        """
        DELETE FROM cart_items
        WHERE id = %s AND user_id = %s
        """,
        (cart_item_id, user["id"]),
        commit=True
    )

    return RedirectResponse("/cart-page", status_code=303)
