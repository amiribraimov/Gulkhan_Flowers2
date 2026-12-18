from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from repository.common import db_execute, get_current_user

router = APIRouter()
templates = Jinja2Templates(directory="templates")

ALLOWED_CART_TABLES = ("cart_items", "ready_bouquet_cart", "custom_bouquet_cart")


def check_quantity(quantity: int):
    if quantity <= 0:
        raise HTTPException(400, "Количество должно быть больше нуля!")


def add_product_to_cart(product_id: int, color: str, quantity: int, user_id: int):
    check_quantity(quantity)

    product = db_execute(
        "SELECT id, name, color, price FROM products WHERE id = %s AND available = TRUE",
        (product_id,),
        fetch="one",
    )
    if product is None:
        raise HTTPException(404, "Цветок не найден!")

    colors = [item.strip() for item in (product[2] or "").split(",") if item.strip()]
    selected_color = None
    for item in colors:
        if item.lower() == color.strip().lower():
            selected_color = item
            break

    if selected_color is None:
        raise HTTPException(400, "Такого цвета нет в наличии!")

    cart_item = db_execute(
        "SELECT id FROM cart_items WHERE user_id = %s AND product_id = %s AND color = %s",
        (user_id, product_id, selected_color),
        fetch="one",
    )

    if cart_item:
        db_execute(
            "UPDATE cart_items SET quantity = quantity + %s WHERE id = %s",
            (quantity, cart_item[0]),
            commit=True,
        )
    else:
        db_execute(
            "INSERT INTO cart_items (user_id, product_id, color, quantity) VALUES (%s, %s, %s, %s)",
            (user_id, product_id, selected_color, quantity),
            commit=True,
        )

    return product


def get_cart_items(user_id: int):
    products = db_execute(
        """
        SELECT cart_items.id, products.name, cart_items.color,
               cart_items.quantity, products.price, products.image, products.available
        FROM cart_items
        JOIN products ON cart_items.product_id = products.id
        WHERE cart_items.user_id = %s
        ORDER BY cart_items.id
        """,
        (user_id,),
        fetch="all",
    ) or []

    ready_bouquets = db_execute(
        """
        SELECT ready_bouquet_cart.id, ready_bouquets.name,
               ready_bouquet_cart.quantity, ready_bouquets.price,
               ready_bouquets.image, ready_bouquets.available
        FROM ready_bouquet_cart
        JOIN ready_bouquets ON ready_bouquet_cart.bouquet_id = ready_bouquets.id
        WHERE ready_bouquet_cart.user_id = %s
        ORDER BY ready_bouquet_cart.id
        """,
        (user_id,),
        fetch="all",
    ) or []

    custom_bouquets = db_execute(
        """
        SELECT custom_bouquet_cart.id, custom_bouquet_cart.quantity,
               bouquets.id, bouquets.total_price
        FROM custom_bouquet_cart
        JOIN bouquets ON custom_bouquet_cart.bouquet_id = bouquets.id
        WHERE custom_bouquet_cart.user_id = %s
        ORDER BY custom_bouquet_cart.id
        """,
        (user_id,),
        fetch="all",
    ) or []

    cart = []
    total_price = 0

    for item in products:
        price = float(item[4])
        item_total = price * item[3]
        if item[6]:
            total_price += item_total
        cart.append(
            {
                "cart_item_id": item[0],
                "flower": item[1],
                "color": item[2],
                "quantity": item[3],
                "price": price,
                "total_price": item_total,
                "image": item[5],
                "available": item[6],
                "item_type": "flower",
            }
        )

    for item in ready_bouquets:
        price = float(item[3])
        item_total = price * item[2]
        if item[5]:
            total_price += item_total
        cart.append(
            {
                "cart_item_id": item[0],
                "flower": item[1],
                "color": "Готовый букет",
                "quantity": item[2],
                "price": price,
                "total_price": item_total,
                "image": item[4],
                "available": item[5],
                "item_type": "ready_bouquet",
            }
        )

    for item in custom_bouquets:
        price = float(item[3])
        item_total = price * item[1]
        total_price += item_total
        cart.append(
            {
                "cart_item_id": item[0],
                "flower": f"Собранный букет №{item[2]}",
                "color": "Индивидуальный состав",
                "quantity": item[1],
                "price": price,
                "total_price": item_total,
                "image": None,
                "available": True,
                "item_type": "custom_bouquet",
            }
        )

    return cart, total_price


@router.post("/cart/add")
def add_to_cart(product_id: int, color: str, quantity: int, user=Depends(get_current_user)):
    product = add_product_to_cart(product_id, color, quantity, user["id"])
    return {
        "message": "Цветок добавлен в корзину!",
        "flower": product[1],
        "color": color,
        "quantity": quantity,
        "price": float(product[3]),
    }


@router.get("/cart")
def get_cart(user=Depends(get_current_user)):
    cart, total_price = get_cart_items(user["id"])
    return {"items": cart, "total_price": total_price}


@router.get("/cart-page")
def cart_page(request: Request, user=Depends(get_current_user)):
    cart, total_price = get_cart_items(user["id"])
    return templates.TemplateResponse(
        request=request,
        name="interface.html",
        context={
            "request": request,
            "user": user,
            "current_user": user,
            "items": cart,
            "total_price": total_price,
            "error": None,
            "message": None,
        },
    )


@router.post("/cart-page/add")
def add_to_cart_page(
    product_id: int = Form(...),
    color: str = Form(...),
    quantity: int = Form(...),
    user=Depends(get_current_user),
):
    add_product_to_cart(product_id, color, quantity, user["id"])
    return RedirectResponse("/cart-page", status_code=303)


def change_quantity(table: str, item_id: int, quantity: int, user_id: int, message: str):
    check_quantity(quantity)
    if table not in ALLOWED_CART_TABLES:
        raise HTTPException(400, "Недопустимая таблица!")

    updated = db_execute(
        f"UPDATE {table} SET quantity = %s WHERE id = %s AND user_id = %s",
        (quantity, item_id, user_id),
        commit=True,
        fetch="rowcount",
    )
    if updated == 0:
        raise HTTPException(404, message)


def delete_cart_item(table: str, item_id: int, user_id: int):
    if table not in ALLOWED_CART_TABLES:
        raise HTTPException(400, "Недопустимая таблица!")

    db_execute(
        f"DELETE FROM {table} WHERE id = %s AND user_id = %s",
        (item_id, user_id),
        commit=True,
    )


@router.post("/cart-page/change/{cart_item_id}")
def change_quantity_page(cart_item_id: int, quantity: int = Form(...), user=Depends(get_current_user)):
    change_quantity("cart_items", cart_item_id, quantity, user["id"], "Цветок в корзине не найден!")
    return RedirectResponse("/cart-page", status_code=303)


@router.post("/cart-page/change-bouquet/{cart_item_id}")
def change_bouquet_quantity_page(cart_item_id: int, quantity: int = Form(...), user=Depends(get_current_user)):
    change_quantity("ready_bouquet_cart", cart_item_id, quantity, user["id"], "Букет в корзине не найден!")
    return RedirectResponse("/cart-page", status_code=303)


@router.post("/cart-page/change-custom-bouquet/{cart_item_id}")
def change_custom_bouquet_quantity_page(cart_item_id: int, quantity: int = Form(...), user=Depends(get_current_user)):
    change_quantity("custom_bouquet_cart", cart_item_id, quantity, user["id"], "Собранный букет не найден!")
    return RedirectResponse("/cart-page", status_code=303)


@router.post("/cart-page/delete/{cart_item_id}")
def delete_from_cart_page(cart_item_id: int, user=Depends(get_current_user)):
    delete_cart_item("cart_items", cart_item_id, user["id"])
    return RedirectResponse("/cart-page", status_code=303)


@router.post("/cart-page/delete-bouquet/{cart_item_id}")
def delete_bouquet_from_cart_page(cart_item_id: int, user=Depends(get_current_user)):
    delete_cart_item("ready_bouquet_cart", cart_item_id, user["id"])
    return RedirectResponse("/cart-page", status_code=303)


@router.post("/cart-page/delete-custom-bouquet/{cart_item_id}")
def delete_custom_bouquet_from_cart_page(cart_item_id: int, user=Depends(get_current_user)):
    delete_cart_item("custom_bouquet_cart", cart_item_id, user["id"])
    return RedirectResponse("/cart-page", status_code=303)