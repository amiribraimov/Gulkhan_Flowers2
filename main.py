import bcrypt
import secrets

from fastapi import FastAPI, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from database import get_connection


# Создание приложения

app = FastAPI(title="Gulkhan Flowers")
security = HTTPBearer(auto_error=False)
active_users = {}


# Работа с базой данных

def db_execute(query, params=(), fetch=None, commit=False):
    connection = get_connection()
    cursor = connection.cursor()

    try:
        cursor.execute(query, params)

        if commit:
            connection.commit()

        if fetch == "one":
            return cursor.fetchone()

        if fetch == "all":
            return cursor.fetchall()

        if fetch == "rowcount":
            return cursor.rowcount

    finally:
        cursor.close()
        connection.close()


# Проверка авторизации

def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
):
    if credentials is None:
        raise HTTPException(401, "Сначала войдите в аккаунт!")

    token = credentials.credentials

    if token not in active_users:
        raise HTTPException(401, "Токен недействителен!")

    user_id = active_users[token]

    user = db_execute(
        "SELECT id, name, login, role FROM users WHERE id = %s",
        (user_id,),
        fetch="one"
    )

    if user is None:
        del active_users[token]
        raise HTTPException(401, "Пользователь не найден!")

    return {
        "id": user[0],
        "name": user[1],
        "login": user[2],
        "role": user[3],
        "token": token
    }


# Проверка ролей

def require_roles(*roles):

    def check_role(user=Depends(get_current_user)):
        if user["role"] not in roles:
            raise HTTPException(403, "У вас нет доступа!")

        return user

    return check_role


# Главная страница

@app.get("/")
def home():
    return {
        "message": "Добро пожаловать в Gulkhan Flowers!",
        "project": "Интернет-магазин цветов",
        "status": "Работает"
    }


# Проверка подключения к базе данных

@app.get("/test-db")
def test_db():
    db_execute("SELECT 1")
    return {"message": "PostgreSQL подключена!"}


# Регистрация пользователя

@app.post("/register")
def register(name: str, login: str, password: str):

    if not name.strip() or not login.strip() or not password:
        raise HTTPException(400, "Заполните все поля!")

    user = db_execute(
        "SELECT id FROM users WHERE login = %s",
        (login,),
        fetch="one"
    )

    if user:
        raise HTTPException(400, "Такой логин уже существует!")

    password_hash = bcrypt.hashpw(
        password.encode(),
        bcrypt.gensalt()
    ).decode()

    db_execute(
        """
        INSERT INTO users (name, login, password, role)
        VALUES (%s, %s, %s, 'customer')
        """,
        (name, login, password_hash),
        commit=True
    )

    return {
        "message": "Регистрация прошла успешно!",
        "role": "customer"
    }


# Вход в аккаунт

@app.post("/login")
def login(login: str, password: str):

    user = db_execute(
        "SELECT id, name, password, role FROM users WHERE login = %s",
        (login,),
        fetch="one"
    )

    if user is None:
        raise HTTPException(401, "Неправильный логин или пароль!")

    password_correct = bcrypt.checkpw(
        password.encode(),
        user[2].encode()
    )

    if not password_correct:
        raise HTTPException(401, "Неправильный логин или пароль!")

    token = secrets.token_hex(32)
    active_users[token] = user[0]

    panels = {
        "super_admin": "/super-admin/users",
        "admin": "/admin",
        "manager": "/manager",
        "customer": "/catalog"
    }

    return {
        "message": "Вход выполнен успешно!",
        "name": user[1],
        "role": user[3],
        "token": token,
        "panel": panels.get(user[3], "/catalog")
    }


# Выход из аккаунта

@app.post("/logout")
def logout(user=Depends(get_current_user)):

    del active_users[user["token"]]

    return {"message": "Вы вышли из аккаунта!"}


# Просмотр профиля

@app.get("/profile")
def profile(user=Depends(get_current_user)):
    return {
        "id": user["id"],
        "name": user["name"],
        "login": user["login"],
        "role": user["role"]
    }


# Просмотр пользователей супер-администратором

@app.get("/super-admin/users")
def super_admin_users(
    user=Depends(require_roles("super_admin"))
):
    users = db_execute(
        "SELECT id, name, login, role FROM users ORDER BY id",
        fetch="all"
    )

    result = []

    for user_data in users:
        result.append({
            "id": user_data[0],
            "name": user_data[1],
            "login": user_data[2],
            "role": user_data[3]
        })

    return result


# Изменение роли пользователя

@app.put("/super-admin/change-role")
def change_role(
    login: str,
    new_role: str,
    user=Depends(require_roles("super_admin"))
):

    if new_role != "admin" and new_role != "manager":
        raise HTTPException(400, "Можно назначить только admin или manager!")

    if login == user["login"]:
        raise HTTPException(400, "Нельзя изменить собственную роль!")

    result = db_execute(
        """
        UPDATE users
        SET role = %s
        WHERE login = %s AND role != 'super_admin'
        """,
        (new_role, login),
        fetch="rowcount",
        commit=True
    )

    if result == 0:
        raise HTTPException(404, "Пользователь не найден или это супер-администратор!")

    return {
        "message": "Роль изменена!",
        "login": login,
        "new_role": new_role
    }


# Панель администратора

@app.get("/admin")
def admin(user=Depends(require_roles("admin", "super_admin"))):
    return {
        "message": "Панель администратора",
        "user": user["name"],
        "functions": [
            "Просмотр цветов",
            "Добавление цветка",
            "Изменение цветка",
            "Удаление цветка"
        ]
    }


# Просмотр товаров администратором

@app.get("/admin/products")
def admin_products(
    user=Depends(require_roles("admin", "super_admin"))
):
    products = db_execute(
        """
        SELECT id, name, category, color, price, description
        FROM products
        ORDER BY id
        """,
        fetch="all"
    )

    result = []

    for product in products:
        result.append({
            "id": product[0],
            "name": product[1],
            "category": product[2],
            "color": product[3],
            "price": float(product[4]),
            "description": product[5]
        })

    return result


# Добавление товара

@app.post("/admin/add-product")
def add_product(
    name: str,
    category: str,
    description: str = "",
    user=Depends(require_roles("admin", "super_admin"))
):
    db_execute(
        """
        INSERT INTO products (name, category, description, price)
        VALUES (%s, %s, %s, 0)
        """,
        (name, category, description),
        commit=True
    )

    return {"message": "Цветок добавлен!"}


# Изменение товара

@app.put("/admin/edit-product/{product_id}")
def edit_product(
    product_id: int,
    name: str,
    category: str,
    description: str,
    color: str,
    user=Depends(require_roles("admin", "super_admin"))
):
    result = db_execute(
        """
        UPDATE products
        SET name = %s, category = %s, description = %s, color = %s
        WHERE id = %s
        """,
        (name, category, description, color, product_id),
        fetch="rowcount",
        commit=True
    )

    if result == 0:
        raise HTTPException(404, "Товар не найден!")

    return {"message": "Информация о цветке изменена!"}


# Удаление товара

@app.delete("/admin/delete-product/{product_id}")
def delete_product(
    product_id: int,
    user=Depends(require_roles("admin", "super_admin"))
):
    result = db_execute(
        "DELETE FROM products WHERE id = %s",
        (product_id,),
        fetch="rowcount",
        commit=True
    )

    if result == 0:
        raise HTTPException(404, "Товар не найден!")

    return {"message": "Цветок удалён!"}


# Панель менеджера

@app.get("/manager")
def manager(
    user=Depends(require_roles("manager", "admin", "super_admin"))
):
    return {
        "message": "Панель менеджера",
        "user": user["name"],
        "functions": [
            "Просмотр цветов",
            "Изменение цен",
            "Изменение доступности",
            "Просмотр заказов"
        ]
    }


# Просмотр товаров менеджером

@app.get("/manager/products")
def manager_products(
    user=Depends(require_roles("manager", "admin", "super_admin"))
):
    products = db_execute(
        """
        SELECT id, name, color, price, available
        FROM products
        ORDER BY id
        """,
        fetch="all"
    )

    result = []

    for product in products:
        result.append({
            "id": product[0],
            "name": product[1],
            "color": product[2],
            "price": float(product[3]),
            "available": product[4]
        })

    return result


# Изменение цены товара

@app.put("/manager/change-price/{product_id}")
def change_price(
    product_id: int,
    price: float,
    user=Depends(require_roles("manager", "admin", "super_admin"))
):
    if price < 0:
        raise HTTPException(400, "Цена не может быть отрицательной!")

    result = db_execute(
        "UPDATE products SET price = %s WHERE id = %s",
        (price, product_id),
        fetch="rowcount",
        commit=True
    )

    if result == 0:
        raise HTTPException(404, "Товар не найден!")

    return {"message": "Цена изменена!"}


# Изменение наличия товара

@app.put("/manager/change-availability/{product_id}")
def change_availability(
    product_id: int,
    available: bool,
    user=Depends(require_roles("manager", "admin", "super_admin"))
):
    result = db_execute(
        "UPDATE products SET available = %s WHERE id = %s",
        (available, product_id),
        fetch="rowcount",
        commit=True
    )

    if result == 0:
        raise HTTPException(404, "Товар не найден!")

    return {"message": "Доступность изменена!"}


# Просмотр заказов

@app.get("/manager/orders")
def manager_orders(
    user=Depends(require_roles("manager", "admin", "super_admin"))
):
    orders = db_execute(
        """
        SELECT id, customer_name, phone, total_price, created_at, status
        FROM orders
        ORDER BY created_at DESC
        """,
        fetch="all"
    )

    result = []

    for order in orders:
        result.append({
            "id": order[0],
            "customer_name": order[1],
            "phone": order[2],
            "total_price": float(order[3]),
            "created_at": str(order[4]),
            "status": order[5]
        })

    return result


# Изменение статуса заказа

@app.put("/manager/change-order-status/{order_id}")
def change_order_status(
    order_id: int,
    status: str,
    user=Depends(require_roles("manager", "admin", "super_admin"))
):
    allowed_statuses = [
        "Новый",
        "В обработке",
        "В доставке",
        "Выполнен",
        "Отменён"
    ]

    if status not in allowed_statuses:
        raise HTTPException(400, "Неправильный статус заказа!")

    result = db_execute(
        "UPDATE orders SET status = %s WHERE id = %s",
        (status, order_id),
        fetch="rowcount",
        commit=True
    )

    if result == 0:
        raise HTTPException(404, "Заказ не найден!")

    return {"message": "Статус заказа изменён!"}




# Просмотр каталога цветов

@app.get("/catalog")
def catalog():
    products = db_execute(
        """
        SELECT id, name, category, color, price, description
        FROM products
        WHERE available = TRUE
        """,
        fetch="all"
    )

    result = []

    for product in products:
        result.append({
            "id": product[0],
            "name": product[1],
            "category": product[2],
            "colors": product[3].split(", ") if product[3] else [],
            "price": float(product[4]),
            "description": product[5]
        })

    return result
# Просмотр готовых букетов

@app.get("/bouquets")
def bouquets():
    return {"message": "Готовые букеты"}


# Просмотр корзины

@app.get("/cart")
def cart(user=Depends(get_current_user)):
    return {
        "message": "Корзина пользователя",
        "user": user["name"]
    } 


