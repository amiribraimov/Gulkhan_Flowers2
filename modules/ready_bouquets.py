from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from repository.common import db_execute, get_current_user

router = APIRouter()
templates = Jinja2Templates(directory="templates")


@router.get("/ready-bouquets")
def ready_bouquets_page(request: Request):
    rows = db_execute(
        "SELECT id, name, description, price, image FROM ready_bouquets WHERE available = TRUE ORDER BY id DESC",
        fetch="all",
    ) or []

    ready_bouquets = [
        {
            "id": b[0],
            "name": b[1],
            "description": b[2],
            "price": float(b[3]),
            "image": b[4],
        }
        for b in rows
    ]

    return templates.TemplateResponse(
        request=request,
        name="interface.html",
        context={
            "request": request,
            "ready_bouquets": ready_bouquets,
            "error": None,
            "message": None,
        },
    )


@router.post("/ready-bouquets/add")
def add_ready_bouquet(
    bouquet_id: int = Form(...),
    quantity: int = Form(1),
    user=Depends(get_current_user),
):
    if quantity <= 0:
        raise HTTPException(400, "Количество должно быть больше нуля!")

    bouquet = db_execute(
        "SELECT id FROM ready_bouquets WHERE id = %s AND available = TRUE",
        (bouquet_id,),
        fetch="one",
    )
    if bouquet is None:
        raise HTTPException(404, "Готовый букет не найден!")

    cart_item = db_execute(
        "SELECT id FROM ready_bouquet_cart WHERE user_id = %s AND bouquet_id = %s",
        (user["id"], bouquet_id),
        fetch="one",
    )

    if cart_item:
        db_execute(
            "UPDATE ready_bouquet_cart SET quantity = quantity + %s WHERE id = %s",
            (quantity, cart_item[0]),
            commit=True,
        )
    else:
        db_execute(
            "INSERT INTO ready_bouquet_cart (user_id, bouquet_id, quantity) VALUES (%s, %s, %s)",
            (user["id"], bouquet_id, quantity),
            commit=True,
        )

    return RedirectResponse("/cart-page", status_code=303)