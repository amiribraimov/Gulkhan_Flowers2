
from fastapi import APIRouter, Request, Depends, Form, HTTPException
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from repository.common import db_execute, get_current_user

router = APIRouter()
templates = Jinja2Templates(directory="templates")


# Страница готовых букетов
@router.get("/ready-bouquets")
def ready_bouquets_page(request: Request):
    bouquets = db_execute(
        """
        SELECT id, name, description, price, image
        FROM ready_bouquets
        WHERE available = TRUE
        ORDER BY id DESC
        """,
        fetch="all"
    ) or []

    ready_bouquets = []

    for bouquet in bouquets:
        ready_bouquets.append({
            "id": bouquet[0],
            "name": bouquet[1],
            "description": bouquet[2],
            "price": float(bouquet[3]),
            "image": bouquet[4]
        })

    return templates.TemplateResponse(
        request=request,
        name="interface.html",
        context={
            "request": request,
            "ready_bouquets": ready_bouquets,
            "error": None,
            "message": None
        }
    )


# Добавление готового букета в корзину
@router.post("/ready-bouquets/add")
def add_ready_bouquet(
    bouquet_id: int = Form(...),
    quantity: int = Form(1),
    user=Depends(get_current_user)
):
    if quantity <= 0:
        raise HTTPException(
            400,
            "Количество должно быть больше нуля!"
        )

    bouquet = db_execute(
        """
        SELECT id
        FROM ready_bouquets
        WHERE id = %s AND available = TRUE
        """,
        (bouquet_id,),
        fetch="one"
    )

    if bouquet is None:
        raise HTTPException(
            404,
            "Готовый букет не найден!"
        )

    cart_item = db_execute(
        """
        SELECT id, quantity
        FROM ready_bouquet_cart
        WHERE user_id = %s AND bouquet_id = %s
        """,
        (user["id"], bouquet_id),
        fetch="one"
    )

    if cart_item:
        db_execute(
            """
            UPDATE ready_bouquet_cart
            SET quantity = quantity + %s
            WHERE id = %s
            """,
            (quantity, cart_item[0]),
            commit=True
        )
    else:
        db_execute(
            """
            INSERT INTO ready_bouquet_cart
            (user_id, bouquet_id, quantity)
            VALUES (%s, %s, %s)
            """,
            (user["id"], bouquet_id, quantity),
            commit=True
        )

    return RedirectResponse(
        "/cart-page",
        status_code=303
    )
