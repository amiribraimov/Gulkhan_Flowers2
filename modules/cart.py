
from fastapi import APIRouter, HTTPException, Depends, Request, Form
from fastapi.templating import Jinja2Templates
from fastapi.responses import RedirectResponse

from repository.common import db_execute, get_current_user

router = APIRouter()
templates = Jinja2Templates(directory="templates")


# Проверка количества
def check_quantity(quantity):
    if quantity <= 0:
        raise HTTPException(400, "Количество должно быть больше нуля!")


# Добавление обычного цветка в корзину
def add_product_to_cart(product_id, color, quantity, user_id):
    check_quantity(quantity)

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
        if item.strip()
    ] if product[2] else []

    selected_color = next(
        (
            item for item in colors
            if item.casefold() == color.strip().casefold()
        ),
        None
    )

    if selected_color is None:
        raise HTTPException(400, "Такого цвета нет в наличии!")

    cart_item = db_execute(
        """
        SELECT id, quantity
        FROM cart_items
        WHERE user_id = %s AND product_id = %s AND color = %s
        """,
        (user_id, product_id, selected_color),
        fetch="one"
    )

    if cart_item:
        db_execute(
            """
            UPDATE cart_items
            SET quantity = quantity + %s
            WHERE id = %s
            """,
            (quantity, cart_item[0]),
            commit=True
        )
    else:
        db_execute(
            """
            INSERT INTO cart_items (user_id, product_id, color, quantity)
            VALUES (%s, %s, %s, %s)
            """,
            (user_id, product_id, selected_color, quantity),
            commit=True
        )

    return product


# Получение всех товаров корзины
def get_cart_items(user_id):
    products = db_execute(
        """
        SELECT cart_items.id,
               products.name,
               cart_items.color,
               cart_items.quantity,
               products.price,
               products.image
        FROM cart_items
        JOIN products ON cart_items.product_id = products.id
        WHERE cart_items.user_id = %s
        ORDER BY cart_items.id
        """,
        (user_id,),
        fetch="all"
    ) or []

    # Готовые букеты
    ready_bouquets = db_execute(
        """
        SELECT ready_bouquet_cart.id,
               ready_bouquets.name,
               ready_bouquet_cart.quantity,
               ready_bouquets.price,
               ready_bouquets.image
        FROM ready_bouquet_cart
        JOIN ready_bouquets
            ON ready_bouquet_cart.bouquet_id = ready_bouquets.id
        WHERE ready_bouquet_cart.user_id = %s
        ORDER BY ready_bouquet_cart.id
        """,
        (user_id,),
        fetch="all"
    ) or []

    # Индивидуальные букеты
    custom_bouquets = db_execute(
        """
        SELECT custom_bouquet_cart.id,
               custom_bouquet_cart.quantity,
               bouquets.id,
               bouquets.total_price
        FROM custom_bouquet_cart
        JOIN bouquets
            ON custom_bouquet_cart.bouquet_id = bouquets.id
        WHERE custom_bouquet_cart.user_id = %s
        ORDER BY custom_bouquet_cart.id
        """,
        (user_id,),
        fetch="all"
    ) or []

    cart = []
    total_price = 0

    # Обычные цветы
    for item in products:
        price = float(item[4])
        item_total = price * item[3]
        total_price += item_total

        cart.append({
            "cart_item_id": item[0],
            "flower": item[1],
            "color": item[2],
            "quantity": item[3],
            "price": price,
            "total_price": item_total,
            "image": item[5],
            "item_type": "flower"
        })

    # Готовые букеты
    for item in ready_bouquets:
        price = float(item[3])
        item_total = price * item[2]
        total_price += item_total

        cart.append({
            "cart_item_id": item[0],
            "flower": item[1],
            "color": "Готовый букет",
            "quantity": item[2],
            "price": price,
            "total_price": item_total,
            "image": item[4],
            "item_type": "ready_bouquet"
        })

    # Индивидуальные букеты
    for item in custom_bouquets:
        price = float(item[3])
        item_total = price * item[1]
        total_price += item_total

        cart.append({
            "cart_item_id": item[0],
            "flower": "Собранный букет №" + str(item[2]),
            "color": "Индивидуальный состав",
            "quantity": item[1],
            "price": price,
            "total_price": item_total,
            "image": None,
            "item_type": "custom_bouquet"
        })

    return cart, total_price


# Добавление цветка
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


# Страница корзины
@router.get("/cart-page")
def cart_page(
    request: Request,
    user=Depends(get_current_user)
):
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
            "message": None
        }
    )


# Добавление цветка со страницы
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

    return RedirectResponse(
        "/cart-page",
        status_code=303
    )


# Изменение количества
def change_quantity(table, item_id, quantity, user_id, message):
    check_quantity(quantity)

    allowed_tables = [
        "cart_items",
        "ready_bouquet_cart",
        "custom_bouquet_cart"
    ]

    if table not in allowed_tables:
        raise HTTPException(400, "Недопустимая таблица!")

    result = db_execute(
        f"""
        UPDATE {table}
        SET quantity = %s
        WHERE id = %s AND user_id = %s
        """,
        (quantity, item_id, user_id),
        commit=True,
        fetch="rowcount"
    )

    if result == 0:
        raise HTTPException(404, message)


# Изменение количества обычного цветка
@router.post("/cart-page/change/{cart_item_id}")
def change_quantity_page(
    cart_item_id: int,
    quantity: int = Form(...),
    user=Depends(get_current_user)
):
    change_quantity(
        "cart_items",
        cart_item_id,
        quantity,
        user["id"],
        "Цветок в корзине не найден!"
    )

    return RedirectResponse("/cart-page", status_code=303)


# Изменение готового букета
@router.post("/cart-page/change-bouquet/{cart_item_id}")
def change_bouquet_quantity_page(
    cart_item_id: int,
    quantity: int = Form(...),
    user=Depends(get_current_user)
):
    change_quantity(
        "ready_bouquet_cart",
        cart_item_id,
        quantity,
        user["id"],
        "Букет в корзине не найден!"
    )

    return RedirectResponse("/cart-page", status_code=303)


# Изменение индивидуального букета
@router.post("/cart-page/change-custom-bouquet/{cart_item_id}")
def change_custom_bouquet_quantity_page(
    cart_item_id: int,
    quantity: int = Form(...),
    user=Depends(get_current_user)
):
    change_quantity(
        "custom_bouquet_cart",
        cart_item_id,
        quantity,
        user["id"],
        "Собранный букет не найден!"
    )

    return RedirectResponse("/cart-page", status_code=303)


# Удаление обычного цветка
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


# Удаление готового букета
@router.post("/cart-page/delete-bouquet/{cart_item_id}")
def delete_bouquet_from_cart_page(
    cart_item_id: int,
    user=Depends(get_current_user)
):
    db_execute(
        """
        DELETE FROM ready_bouquet_cart
        WHERE id = %s AND user_id = %s
        """,
        (cart_item_id, user["id"]),
        commit=True
    )

    return RedirectResponse("/cart-page", status_code=303)


# Удаление индивидуального букета
@router.post("/cart-page/delete-custom-bouquet/{cart_item_id}")
def delete_custom_bouquet_from_cart_page(
    cart_item_id: int,
    user=Depends(get_current_user)
):
    db_execute(
        """
        DELETE FROM custom_bouquet_cart
        WHERE id = %s AND user_id = %s
        """,
        (cart_item_id, user["id"]),
        commit=True
    )

    return RedirectResponse("/cart-page", status_code=303)
