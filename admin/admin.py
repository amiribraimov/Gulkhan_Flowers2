
import io
import json
import zipfile
from datetime import datetime, date
from decimal import Decimal
from typing import Literal

from psycopg2 import IntegrityError

from fastapi import APIRouter, HTTPException, Depends, Request, Form
from fastapi.responses import RedirectResponse, StreamingResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from repository.common import db_execute, require_roles
from repository.database import get_connection

router = APIRouter()
templates = Jinja2Templates(directory="templates")


class ProductPayload(BaseModel):
    name: str = Field(..., min_length=1)
    category: str = Field(..., min_length=1)
    color: str = Field(..., min_length=1)
    price: float = Field(..., gt=0)
    description: str = ""
    image: str = ""


# Преобразование данных для JSON
def _serialize_val(val):
    if isinstance(val, (datetime, date)):
        return val.isoformat()
    if isinstance(val, Decimal):
        return float(val)
    return val


# Преобразование данных для SQL
def _sql_literal(val):
    if val is None:
        return "NULL"

    if isinstance(val, bool):
        return "TRUE" if val else "FALSE"

    if isinstance(val, (int, float, Decimal)):
        return str(val)

    if isinstance(val, (datetime, date)):
        return f"'{val.isoformat()}'"

    escaped = str(val).replace("'", "''")
    return f"'{escaped}'"


# Главная панель администратора
@router.get("/admin")
def admin_panel(request: Request, user=Depends(require_roles("admin"))):
    return templates.TemplateResponse(
        request=request,
        name="interface.html",
        context={
            "request": request,
            "page": "admin",
            "user": user,
            "error": None,
            "message": None,
        },
    )


# Резервная копия базы данных
@router.get("/admin/backup-db")
def backup_database(user=Depends(require_roles("admin"))):
    conn = get_connection()
    cursor = conn.cursor()

    try:
        cursor.execute("""
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = 'public'
            AND table_type = 'BASE TABLE'
            ORDER BY table_name
        """)

        tables = [row[0] for row in cursor.fetchall()]

        backup = {
            "created_at": datetime.now().isoformat(),
            "database": "gulkhan_flowers",
            "tables": {}
        }

        sql = [
            "-- Gulkhan Flowers backup",
            "BEGIN;"
        ]

        for table in tables:
            cursor.execute(f'SELECT * FROM "{table}"')

            columns = [
                desc[0] for desc in cursor.description
            ]

            rows = cursor.fetchall()

            backup["tables"][table] = [
                {
                    col: _serialize_val(value)
                    for col, value in zip(columns, row)
                }
                for row in rows
            ]

            sql.append(f"-- Table: {table}")

            if rows:
                col_names = ", ".join(
                    f'"{col}"' for col in columns
                )

                for row in rows:
                    values = ", ".join(
                        _sql_literal(value) for value in row
                    )

                    sql.append(
                        f'INSERT INTO "{table}" ({col_names}) '
                        f'VALUES ({values}) ON CONFLICT DO NOTHING;'
                    )

        sql.append("COMMIT;")

        buffer = io.BytesIO()

        with zipfile.ZipFile(
            buffer,
            "w",
            zipfile.ZIP_DEFLATED
        ) as archive:

            archive.writestr(
                "backup.sql",
                "\n".join(sql)
            )

            archive.writestr(
                "backup.json",
                json.dumps(
                    backup,
                    ensure_ascii=False,
                    indent=2
                )
            )

        buffer.seek(0)

        filename = (
            "gulkhan_backup_"
            + datetime.now().strftime("%Y%m%d_%H%M%S")
            + ".zip"
        )

        return StreamingResponse(
            buffer,
            media_type="application/zip",
            headers={
                "Content-Disposition":
                f'attachment; filename="{filename}"'
            }
        )

    finally:
        cursor.close()
        conn.close()


# Получение пользователей
def load_users():
    users = db_execute(
        "SELECT id, name, login, role FROM users ORDER BY id",
        fetch="all",
    ) or []

    return [
        {
            "id": u[0],
            "name": u[1],
            "login": u[2],
            "role": u[3]
        }
        for u in users
    ]


@router.get("/admin/users")
def get_users(user=Depends(require_roles("admin"))):
    return load_users()


# Изменение роли пользователя
def update_role(login, role, user):
    target = db_execute(
        "SELECT id FROM users WHERE login = %s",
        (login,),
        fetch="one",
    )

    if target is None:
        raise HTTPException(404, "Пользователь не найден!")

    if target[0] == user["id"]:
        raise HTTPException(400, "Нельзя изменить собственную роль!")

    db_execute(
        "UPDATE users SET role = %s WHERE login = %s",
        (role, login),
        commit=True,
    )


@router.put("/admin/change-role")
def change_role(
    login: str,
    role: Literal["admin", "manager", "customer"],
    user=Depends(require_roles("admin")),
):
    update_role(login, role, user)
    return {"message": "Роль пользователя изменена!"}


# Получение товаров
def load_products():
    products = db_execute(
        """
        SELECT id, name, category, color, price, description, image
        FROM products
        ORDER BY id
        """,
        fetch="all",
    ) or []

    return [
        {
            "id": p[0],
            "name": p[1],
            "category": p[2],
            "color": p[3],
            "price": float(p[4]),
            "description": p[5],
            "image": p[6],
        }
        for p in products
    ]


@router.get("/admin/products")
def get_products(user=Depends(require_roles("admin"))):
    return load_products()


# Добавление товара
def add_product(name, category, color, price, description="", image=""):
    if not name.strip() or not category.strip() or not color.strip():
        raise HTTPException(400, "Заполните обязательные поля!")

    if price <= 0:
        raise HTTPException(400, "Цена должна быть больше нуля!")

    clean_image = image.strip() or None

    db_execute(
        """
        INSERT INTO products
        (name, category, color, price, description, image)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (
            name.strip(),
            category.strip(),
            color.strip(),
            price,
            description.strip(),
            clean_image,
        ),
        commit=True,
    )


@router.post("/admin/add-product")
def add_product_route(
    payload: ProductPayload,
    user=Depends(require_roles("admin")),
):
    add_product(
        payload.name,
        payload.category,
        payload.color,
        payload.price,
        payload.description,
        payload.image,
    )

    return {"message": "Товар добавлен!"}


# Изменение товара
def edit_product(product_id, name, category, color, price, description="", image=""):
    if not name.strip() or not category.strip() or not color.strip():
        raise HTTPException(400, "Заполните обязательные поля!")

    if price <= 0:
        raise HTTPException(400, "Цена должна быть больше нуля!")

    product = db_execute(
        "SELECT id FROM products WHERE id = %s",
        (product_id,),
        fetch="one",
    )

    if product is None:
        raise HTTPException(404, "Товар не найден!")

    clean_image = image.strip() or None

    db_execute(
        """
        UPDATE products
        SET name = %s, category = %s, color = %s,
            price = %s, description = %s, image = %s
        WHERE id = %s
        """,
        (
            name.strip(),
            category.strip(),
            color.strip(),
            price,
            description.strip(),
            clean_image,
            product_id,
        ),
        commit=True,
    )


@router.put("/admin/edit-product/{product_id}")
def edit_product_route(
    product_id: int,
    payload: ProductPayload,
    user=Depends(require_roles("admin")),
):
    edit_product(
        product_id,
        payload.name,
        payload.category,
        payload.color,
        payload.price,
        payload.description,
        payload.image,
    )

    return {"message": "Товар изменён!"}


# Удаление товара
def remove_product(product_id):
    product = db_execute(
        "SELECT id FROM products WHERE id = %s",
        (product_id,),
        fetch="one",
    )

    if product is None:
        raise HTTPException(404, "Товар не найден!")

    try:
        db_execute(
            "DELETE FROM products WHERE id = %s",
            (product_id,),
            commit=True,
        )

    except IntegrityError:
        db_execute(
            "UPDATE products SET available = FALSE WHERE id = %s",
            (product_id,),
            commit=True,
        )


@router.delete("/admin/delete-product/{product_id}")
def delete_product(
    product_id: int,
    user=Depends(require_roles("admin"))
):
    remove_product(product_id)
    return {"message": "Товар удалён!"}


# Страница товаров
@router.get("/admin/products-page")
def products_page(request: Request, user=Depends(require_roles("admin"))):
    return templates.TemplateResponse(
        request=request,
        name="interface.html",
        context={
            "request": request,
            "page": "admin_products",
            "user": user,
            "products": load_products(),
            "error": None,
            "message": None,
        },
    )


# Добавление товара через HTML
@router.post("/admin/add-product-page")
def add_product_page(
    name: str = Form(...),
    category: str = Form(...),
    color: str = Form(...),
    price: float = Form(...),
    description: str = Form(""),
    image: str = Form(""),
    user=Depends(require_roles("admin")),
):
    add_product(name, category, color, price, description, image)
    return RedirectResponse("/admin/products-page", status_code=303)


# Изменение товара через HTML
@router.post("/admin/edit-product-page/{product_id}")
def edit_product_page(
    product_id: int,
    name: str = Form(...),
    category: str = Form(...),
    color: str = Form(...),
    price: float = Form(...),
    description: str = Form(""),
    image: str = Form(""),
    user=Depends(require_roles("admin")),
):
    edit_product(product_id, name, category, color, price, description, image)
    return RedirectResponse("/admin/products-page", status_code=303)


# Удаление товара через HTML
@router.post("/admin/delete-product-page/{product_id}")
def delete_product_page(product_id: int, user=Depends(require_roles("admin"))):
    remove_product(product_id)
    return RedirectResponse("/admin/products-page", status_code=303)


# Страница пользователей
@router.get("/admin/users-page")
def users_page(request: Request, user=Depends(require_roles("admin"))):
    return templates.TemplateResponse(
        request=request,
        name="interface.html",
        context={
            "request": request,
            "page": "admin_users",
            "user": user,
            "users": load_users(),
            "error": None,
            "message": None,
        },
    )


# Изменение роли через HTML
@router.post("/admin/change-role-page")
def change_role_page(
    login: str = Form(...),
    role: Literal["admin", "manager", "customer"] = Form(...),
    user=Depends(require_roles("admin")),
):
    update_role(login, role, user)
    return RedirectResponse("/admin/users-page", status_code=303)


# Аналитика магазина
@router.get("/admin/analytics-page")
def analytics_page(request: Request, user=Depends(require_roles("admin"))):
    result = db_execute(
        """
        SELECT COUNT(*),
            COUNT(*) FILTER (WHERE status = 'Новый'),
            COUNT(*) FILTER (WHERE status = 'В обработке'),
            COUNT(*) FILTER (WHERE status = 'В доставке'),
            COUNT(*) FILTER (WHERE status = 'Выполнен'),
            COUNT(*) FILTER (WHERE status = 'Отменён'),
            COALESCE(SUM(total_price) FILTER (WHERE status = 'Выполнен'), 0)
        FROM orders
        """,
        fetch="one",
    )

    total, new_orders, processing, delivery, completed, cancelled, revenue = result
    active = new_orders + processing + delivery

    percent = lambda value: round(value / total * 100, 1) if total else 0

    analytics = {
        "total": total,
        "new": new_orders,
        "processing": processing,
        "delivery": delivery,
        "completed": completed,
        "cancelled": cancelled,
        "active": active,
        "revenue": float(revenue),
        "completed_percent": percent(completed),
        "cancelled_percent": percent(cancelled),
        "active_percent": percent(active),
    }

    return templates.TemplateResponse(
        request=request,
        name="interface.html",
        context={
            "request": request,
            "page": "admin_analytics",
            "user": user,
            "analytics": analytics,
            "error": None,
            "message": None,
        },
    )
