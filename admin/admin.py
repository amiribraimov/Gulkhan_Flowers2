
from typing import Literal

from fastapi import APIRouter, HTTPException, Depends, Request, Form
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from repository.common import db_execute, require_roles

router = APIRouter()
templates = Jinja2Templates(directory="templates")


# Главная страница администратора
@router.get("/admin")
def admin_panel(
    request: Request,
    user=Depends(require_roles("admin"))
):
    return templates.TemplateResponse(
        request=request,
        name="admin.html",
        context={"user": user}
    )


# Получение пользователей
@router.get("/admin/users")
def get_users(user=Depends(require_roles("admin"))):
    users = db_execute("""
        SELECT id, name, login, role
        FROM users
        ORDER BY id
    """, fetch="all")

    return [
        {
            "id": item[0],
            "name": item[1],
            "login": item[2],
            "role": item[3]
        }
        for item in users
    ]


# Изменение роли пользователя
@router.put("/admin/change-role")
def change_role(
    login: str,
    role: Literal["admin", "manager", "customer"],
    user=Depends(require_roles("admin"))
):
    target = db_execute(
        "SELECT id FROM users WHERE login = %s",
        (login,),
        fetch="one"
    )

    if target is None:
        raise HTTPException(404, "Пользователь не найден!")

    if target[0] == user["id"]:
        raise HTTPException(400, "Нельзя изменить собственную роль!")

    db_execute("""
        UPDATE users
        SET role = %s
        WHERE login = %s
    """, (role, login), commit=True)

    return {"message": "Роль пользователя изменена!"}


# Получение товаров
@router.get("/admin/products")
def get_products(user=Depends(require_roles("admin"))):
    products = db_execute("""
        SELECT id, name, category, color, price, description
        FROM products
        ORDER BY id
    """, fetch="all")

    return [
        {
            "id": item[0],
            "name": item[1],
            "category": item[2],
            "color": item[3],
            "price": float(item[4]),
            "description": item[5]
        }
        for item in products
    ]


# Добавление товара через API
@router.post("/admin/add-product")
def add_product(
    name: str,
    category: str,
    color: str,
    price: float,
    description: str,
    user=Depends(require_roles("admin"))
):
    if not name.strip() or not category.strip() or not color.strip():
        raise HTTPException(400, "Заполните обязательные поля!")

    if price <= 0:
        raise HTTPException(400, "Цена должна быть больше нуля!")

    db_execute("""
        INSERT INTO products
        (name, category, color, price, description)
        VALUES (%s, %s, %s, %s, %s)
    """, (name, category, color, price, description), commit=True)

    return {"message": "Товар добавлен!"}


# Изменение товара через API
@router.put("/admin/edit-product/{product_id}")
def edit_product(
    product_id: int,
    name: str,
    category: str,
    color: str,
    price: float,
    description: str,
    user=Depends(require_roles("admin"))
):
    if not name.strip() or not category.strip() or not color.strip():
        raise HTTPException(400, "Заполните обязательные поля!")

    if price <= 0:
        raise HTTPException(400, "Цена должна быть больше нуля!")

    product = db_execute(
        "SELECT id FROM products WHERE id = %s",
        (product_id,),
        fetch="one"
    )

    if product is None:
        raise HTTPException(404, "Товар не найден!")

    db_execute("""
        UPDATE products
        SET name = %s,
            category = %s,
            color = %s,
            price = %s,
            description = %s
        WHERE id = %s
    """, (name, category, color, price, description, product_id), commit=True)

    return {"message": "Товар изменён!"}


# Удаление товара через API
@router.delete("/admin/delete-product/{product_id}")
def delete_product(
    product_id: int,
    user=Depends(require_roles("admin"))
):
    product = db_execute(
        "SELECT id FROM products WHERE id = %s",
        (product_id,),
        fetch="one"
    )

    if product is None:
        raise HTTPException(404, "Товар не найден!")

    db_execute(
        "DELETE FROM products WHERE id = %s",
        (product_id,),
        commit=True
    )

    return {"message": "Товар удалён!"}


# HTML-страница товаров
@router.get("/admin/products-page")
def products_page(
    request: Request,
    user=Depends(require_roles("admin"))
):
    products = db_execute("""
        SELECT id, name, category, color, price, description
        FROM products
        ORDER BY id
    """, fetch="all")

    products_list = []

    for item in products:
        products_list.append({
            "id": item[0],
            "name": item[1],
            "category": item[2],
            "color": item[3],
            "price": float(item[4]),
            "description": item[5]
        })

    return templates.TemplateResponse(
        request=request,
        name="admin_products.html",
        context={
            "user": user,
            "products": products_list
        }
    )


# Добавление товара через HTML
@router.post("/admin/add-product-page")
def add_product_page(
    name: str = Form(...),
    category: str = Form(...),
    color: str = Form(...),
    price: float = Form(...),
    description: str = Form(""),
    user=Depends(require_roles("admin"))
):
    add_product(name, category, color, price, description, user)

    return RedirectResponse(
        "/admin/products-page",
        status_code=303
    )


# Изменение товара через HTML
@router.post("/admin/edit-product-page/{product_id}")
def edit_product_page(
    product_id: int,
    name: str = Form(...),
    category: str = Form(...),
    color: str = Form(...),
    price: float = Form(...),
    description: str = Form(""),
    user=Depends(require_roles("admin"))
):
    edit_product(
        product_id,
        name,
        category,
        color,
        price,
        description,
        user
    )

    return RedirectResponse(
        "/admin/products-page",
        status_code=303
    )


# Удаление товара через HTML
@router.post("/admin/delete-product-page/{product_id}")
def delete_product_page(
    product_id: int,
    user=Depends(require_roles("admin"))
):
    delete_product(product_id, user)

    return RedirectResponse(
        "/admin/products-page",
        status_code=303
    )

# Страница управления пользователями
@router.get("/admin/users-page")
def users_page(
    request: Request,
    user=Depends(require_roles("admin"))
):
    users = db_execute("""
        SELECT id, name, login, role
        FROM users
        ORDER BY id
    """, fetch="all")

    users_list = []

    for item in users:
        users_list.append({
            "id": item[0],
            "name": item[1],
            "login": item[2],
            "role": item[3]
        })

    return templates.TemplateResponse(
        request=request,
        name="admin_users.html",
        context={
            "user": user,
            "users": users_list
        }
    )


# Изменение роли через HTML
@router.post("/admin/change-role-page")
def change_role_page(
    login: str = Form(...),
    role: Literal["admin", "manager", "customer"] = Form(...),
    user=Depends(require_roles("admin"))
):
    change_role(login, role, user)

    return RedirectResponse(
        "/admin/users-page",
        status_code=303
    )
