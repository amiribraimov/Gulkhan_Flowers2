from fastapi import APIRouter, Request
from fastapi.templating import Jinja2Templates

from repository.common import db_execute

router = APIRouter()
templates = Jinja2Templates(directory="templates")


def parse_colors(color_text: str | None) -> list[str]:
    if not color_text:
        return []
    return [color.strip() for color in color_text.split(",") if color.strip()]


@router.get("/catalog")
def catalog(request: Request):
    rows = db_execute(
        """
        SELECT id, name, category, color, price, description, image
        FROM products
        WHERE available = TRUE
        ORDER BY id
        """,
        fetch="all",
    ) or []

    flowers = [
        {
            "id": p[0],
            "name": p[1],
            "category": p[2],
            "colors": parse_colors(p[3]),
            "price": float(p[4]),
            "description": p[5],
            "image": p[6] or None,
        }
        for p in rows
    ]

    return templates.TemplateResponse(
        request=request,
        name="interface.html",
        context={
            "request": request,
            "products": flowers,
        },
    )