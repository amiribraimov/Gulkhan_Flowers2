import io
import json
import zipfile
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse, StreamingResponse
from fastapi.templating import Jinja2Templates
from psycopg2 import IntegrityError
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


def _serialize_val(val):
    if isinstance(val, (datetime, date)):
        return val.isoformat()
    if isinstance(val, Decimal):
        return float(val)
    return val


def _sql_literal(val):
    if val is None:
        return "NULL"
    if isinstance(val, bool):
        return "TRUE" if val else "FALSE"
    if isinstance(val, (int, float, Decimal)):
        return str(val)
    if isinstance(val, (datetime, date)):
        return f"'{val.isoformat()}'"
    text = str(val).replace("'", "''")
    return f"'{text}'"


def _clean_product(name, category, color, price, description, image):
    name = name.strip()
    category = category.strip()
    color = color.strip()

    if not name or not category or not color:
        raise HTTPException(400, "Заполните обязательные поля!")
    if price <= 0:
        raise HTTPException(400, "Цена должна быть больше нуля!")

    return name, category, color, price, description.strip(), (image.strip() or None)


def render_admin(request: Request, page: str, user, **extra):
    context = {
        "request": request,
        "page": page,
        "user": user,
        "error": None,
        "message": None,
    }
    context.update(extra)
    return templates.TemplateResponse(request=request, name="interface.html", context=context)


@router.get("/admin")
def admin_panel(request: Request, user=Depends(require_roles("admin"))):
    return render_admin(request, "admin", user)


@router.get("/admin/backup-db")
def backup_database(user=Depends(require_roles("admin"))):
    conn = get_connection()
    cursor = conn.cursor()

    try:
        cursor.execute(
            """
            SELECT table_name FROM information_schema.tables
            WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
            ORDER BY table_name
            """
        )
        tables = [row[0] for row in cursor.fetchall()]

        backup = {"created_at": datetime.now().isoformat(), "database": "gulkhan_flowers", "tables": {}}
        sql = ["-- Gulkhan Flowers backup", "BEGIN;"]

        for table in tables:
            cursor.execute(f'SELECT * FROM "{table}"')
            columns = [col[0] for col in cursor.description]
            rows = cursor.fetchall()

            table_data = []
            for row in rows:
                row_dict = {}
                for i in range(len(columns)):
                    row_dict[columns[i]] = _serialize_val(row[i])
                table_data.append(row_dict)
            backup["tables"][table] = table_data

            sql.append(f"-- Table: {table}")
            col_names = ", ".join(f'"{c}"' for c in columns)
            for row in rows:
                values = ", ".join(_sql_literal(v) for v in row)
                sql.append(f'INSERT INTO "{table}" ({col_names}) VALUES ({values}) ON CONFLICT DO NOTHING;')

        sql.append("COMMIT;")

        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("backup.sql", "\n".join(sql))
            archive.writestr("backup.json", json.dumps(backup, ensure_ascii=False, indent=2))
        buffer.seek(0)

        filename = f"gulkhan_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip"
        return StreamingResponse(
            buffer,
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    finally:
        cursor.close()
        conn.close()


def load_users():
    rows = db_execute("SELECT id, name, login, role FROM users ORDER BY id", fetch="all") or []
    return [{"id": r[0], "name": r[1], "login": r[2], "role": r[3]} for r in rows]


@router.get("/admin/users")
def get_users(user=Depends(require_roles("admin"))):
    return load_users()


def update_role(login, role, user):
    target = db_execute("SELECT id FROM users WHERE login = %s", (login,), fetch="one")
    if target is None:
        raise HTTPException(404, "Пользователь не найден!")
    if target[0] == user["id"]:
        raise HTTPException(400, "Нельзя изменить собственную роль!")

    db_execute("UPDATE users SET role = %s WHERE login = %s", (role, login), commit=True)


@router.put("/admin/change-role")
def change_role(
    login: str,
    role: Literal["admin", "manager", "customer"],
    user=Depends(require_roles("admin")),
):
    update_role(login, role, user)
    return {"message": "Роль пользователя изменена!"}


def load_products():
    rows = db_execute(
        "SELECT id, name, category, color, price, description, image FROM products ORDER BY id",
        fetch="all",
    ) or []
    return [
        {
            "id": r[0],
            "name": r[1],
            "category": r[2],
            "color": r[3],
            "price": float(r[4]),
            "description": r[5],
            "image": r[6],
        }
        for r in rows
    ]


@router.get("/admin/products")
def get_products(user=Depends(require_roles("admin"))):
    return load_products()


def add_product(name, category, color, price, description="", image=""):
    data = _clean_product(name, category, color, price, description, image)
    db_execute(
        "INSERT INTO products (name, category, color, price, description, image) VALUES (%s, %s, %s, %s, %s, %s)",
        data,
        commit=True,
    )


@router.post("/admin/add-product")
def add_product_route(payload: ProductPayload, user=Depends(require_roles("admin"))):
    add_product(payload.name, payload.category, payload.color, payload.price, payload.description, payload.image)
    return {"message": "Товар добавлен!"}


def edit_product(product_id, name, category, color, price, description="", image=""):
    name, category, color, price, description, image = _clean_product(
        name, category, color, price, description, image
    )
    exists = db_execute("SELECT id FROM products WHERE id = %s", (product_id,), fetch="one")
    if exists is None:
        raise HTTPException(404, "Товар не найден!")

    db_execute(
        """
        UPDATE products
        SET name = %s, category = %s, color = %s, price = %s, description = %s, image = %s
        WHERE id = %s
        """,
        (name, category, color, price, description, image, product_id),
        commit=True,
    )


@router.put("/admin/edit-product/{product_id}")
def edit_product_route(product_id: int, payload: ProductPayload, user=Depends(require_roles("admin"))):
    edit_product(product_id, payload.name, payload.category, payload.color, payload.price, payload.description, payload.image)
    return {"message": "Товар изменён!"}


def remove_product(product_id):
    exists = db_execute("SELECT id FROM products WHERE id = %s", (product_id,), fetch="one")
    if exists is None:
        raise HTTPException(404, "Товар не найден!")

    try:
        db_execute("DELETE FROM products WHERE id = %s", (product_id,), commit=True)
    except IntegrityError:
        db_execute("UPDATE products SET available = FALSE WHERE id = %s", (product_id,), commit=True)


@router.delete("/admin/delete-product/{product_id}")
def delete_product(product_id: int, user=Depends(require_roles("admin"))):
    remove_product(product_id)
    return {"message": "Товар удалён!"}


@router.get("/admin/products-page")
def products_page(request: Request, user=Depends(require_roles("admin"))):
    return render_admin(request, "admin_products", user, products=load_products())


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


@router.post("/admin/delete-product-page/{product_id}")
def delete_product_page(product_id: int, user=Depends(require_roles("admin"))):
    remove_product(product_id)
    return RedirectResponse("/admin/products-page", status_code=303)


@router.get("/admin/users-page")
def users_page(request: Request, user=Depends(require_roles("admin"))):
    return render_admin(request, "admin_users", user, users=load_users())


@router.post("/admin/change-role-page")
def change_role_page(
    login: str = Form(...),
    role: Literal["admin", "manager", "customer"] = Form(...),
    user=Depends(require_roles("admin")),
):
    update_role(login, role, user)
    return RedirectResponse("/admin/users-page", status_code=303)


@router.get("/admin/analytics-page")
def analytics_page(request: Request, user=Depends(require_roles("admin"))):
    total, new_cnt, proc_cnt, deliv_cnt, done_cnt, cancel_cnt, revenue = db_execute(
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
    active_cnt = new_cnt + proc_cnt + deliv_cnt

    def pct(val):
        return round(val / total * 100, 1) if total else 0

    analytics = {
        "total": total,
        "new": new_cnt,
        "processing": proc_cnt,
        "delivery": deliv_cnt,
        "completed": done_cnt,
        "cancelled": cancel_cnt,
        "active": active_cnt,
        "revenue": float(revenue),
        "completed_percent": pct(done_cnt),
        "cancelled_percent": pct(cancel_cnt),
        "active_percent": pct(active_cnt),
    }
    return render_admin(request, "admin_analytics", user, analytics=analytics)