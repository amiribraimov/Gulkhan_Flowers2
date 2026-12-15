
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

    flowers = []

    for item in products:
        flowers.append({
            "id": item[0],
            "name": item[1],
            "category": item[2],
            "colors": [
                color.strip()
                for color in item[3].split(",")
            ] if item[3] else [],
            "price": float(item[4]),
            "description": item[5],
            "image": item[6]
        })

    return templates.TemplateResponse(
        request=request,
        name="catalog.html",
        context={"products": flowers}
    )
