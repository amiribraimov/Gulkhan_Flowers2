
from fastapi import APIRouter, Request
from fastapi.templating import Jinja2Templates

from repository.common import db_execute

router = APIRouter()
templates = Jinja2Templates(directory="templates")


# Каталог доступных цветов
@router.get("/catalog")
def catalog(request: Request):
    products = db_execute(
        """
        SELECT id, name, category, color, price, description, image
        FROM products
        WHERE available = TRUE
        """,
        fetch="all"
    )

    flowers = [
        {
            "id": p[0],
            "name": p[1],
            "category": p[2],
            "colors": [c.strip() for c in p[3].split(",") if c.strip()] if p[3] else [],
            "price": float(p[4]),
            "description": p[5],
            "image": p[6] or None
        }
        for p in products
    ]

    return templates.TemplateResponse(
        request=request,
        name="interface.html",
        context={"products": flowers}
    )
