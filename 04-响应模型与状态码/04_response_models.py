"""
第 4 章：响应模型与状态码

本文件演示 FastAPI 的"响应模型"（response_model）与状态码：
    1. 为什么需要响应模型——让接口的返回值"有结构、有约束、可预期"；
    2. response_model 的基本用法与自动数据过滤（隐藏 password 等内部字段）；
    3. 响应模型对嵌套模型同样生效；
    4. 状态码：默认 200、status_code 参数、fastapi.status 常量；
    5. POST 创建资源返回 201 的惯例；
    6. response_model_exclude_unset / response_model_exclude / response_model_include；
    7. 直接返回 dict 与返回模型对象的区别（响应校验发生在返回时）。

运行方式（任选其一）：
    1. 命令行（推荐，带自动重启）：
       uvicorn 04_response_models:app --reload --port 8004
    2. 直接运行本文件：
       python 04_response_models.py

启动后打开 http://127.0.0.1:8004/docs 查看交互式文档，
或在浏览器直接访问下面的演示端点。
"""

from fastapi import FastAPI, status
from pydantic import BaseModel

app = FastAPI(title="第 4 章：响应模型与状态码")


# ============ 模型定义 ============
# 商品"对外"模型：客户端能看到的字段
class Item(BaseModel):
    id: int
    name: str
    price: float
    is_offer: bool | None = None


# 用户"对外"模型：没有任何敏感字段
class User(BaseModel):
    id: int
    username: str
    email: str
    is_active: bool = True


# 用户"数据库内部"模型：比 User 多一个 password 字段。
# 它继承 User，所以拥有 User 的全部字段。
class UserInDB(User):
    password: str


# 创建用户时的请求体模型（第 3 章的知识：请求体校验）
class UserCreate(BaseModel):
    username: str
    email: str
    password: str
    is_active: bool = True


# 嵌套模型演示：订单里有一行一行的商品
class OrderItem(BaseModel):
    name: str
    price: float


class Order(BaseModel):
    id: int
    customer: str
    items: list[OrderItem]


# ============ 模拟"数据库" ============
# 真实项目中这里是数据库表；为了演示，先写死在内存里。
# 注意：内部模型 UserInDB 带有 password，绝不能原样返回给客户端。
fake_users_db: dict[int, UserInDB] = {
    1: UserInDB(id=1, username="alice", email="alice@example.com", password="secret-123"),
    2: UserInDB(id=2, username="bob", email="bob@example.com", password="bob-pass-456"),
}

# 商品数据：字典里故意多放一个内部字段 cost_price（进货价），用于演示泄漏与过滤
fake_items_db: dict[int, dict] = {
    1: {"id": 1, "name": "笔记本电脑", "price": 6999.0, "is_offer": True, "cost_price": 5500.0},
    2: {"id": 2, "name": "机械键盘", "price": 399.0, "is_offer": False, "cost_price": 260.0},
}


# ============ 演示 1：为什么需要响应模型 ============
# 这个端点没有声明 response_model：函数返回什么，客户端就看到什么。
# 字典里多余的内部字段 cost_price（进货价）会原样泄漏出去——这就是问题所在。
@app.get("/items/raw/{item_id}")
def get_item_raw(item_id: int):
    return fake_items_db[item_id]


# ============ 演示 2：response_model 基本用法与数据过滤 ============
# 声明 response_model=Item 后，FastAPI 会按 Item 的结构"过滤"返回值：
# 字典里多余的 cost_price 被自动剔除，只返回声明过的字段。
@app.get("/items/{item_id}", response_model=Item)
def get_item(item_id: int):
    return fake_items_db[item_id]


# 更经典的场景：用户对象。数据库里的用户带 password，但响应模型只声明了 User。
# 无论返回 UserInDB 实例还是字典，password 都会被自动隐藏。
@app.get("/users/{user_id}", response_model=User)
def get_user(user_id: int):
    return fake_users_db[user_id]


# ============ 演示 3：响应模型对嵌套模型同样生效 ============
# Order 内部嵌套了 list[OrderItem]。返回数据里即使有多余字段
# （顶层的 internal_note、内层的 supplier_note），也会被逐层过滤掉。
@app.get("/orders/{order_id}", response_model=Order)
def get_order(order_id: int):
    return {
        "id": order_id,
        "customer": "张三",
        "items": [
            {"name": "键盘", "price": 199.0, "supplier_note": "内部信息：国产"},
            {"name": "鼠标", "price": 89.0, "supplier_note": "内部信息：库存紧张"},
        ],
        "internal_note": "优先发货",
    }


# ============ 演示 4：状态码 ============
# 不指定 status_code 时，默认返回 200（成功）。
@app.get("/ping")
def ping():
    return {"message": "pong"}


# 删除成功后没有内容要返回：用 204 No Content 表达"操作成功但响应体为空"。
# status 是 fastapi.status 模块：status.HTTP_204_NO_CONTENT 就是数字 204。
@app.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(user_id: int):
    fake_users_db.pop(user_id, None)


# ============ 演示 5：POST 创建资源返回 201 ============
# REST 惯例：创建资源成功应返回 201 Created，而不是默认的 200。
# 输入用请求体模型 UserCreate（第 3 章知识），输出用响应模型 User（隐藏 password）。
@app.post("/users", response_model=User, status_code=status.HTTP_201_CREATED)
def create_user(payload: UserCreate):
    new_id = max(fake_users_db) + 1  # 模拟数据库自增主键
    new_user = UserInDB(
        id=new_id,
        username=payload.username,
        email=payload.email,
        password=payload.password,
        is_active=payload.is_active,
    )
    fake_users_db[new_id] = new_user
    # 返回内部对象也没关系：response_model=User 会把 password 过滤掉
    return new_user


# ============ 演示 6：精细控制返回字段 ============
# response_model_exclude_unset=True：只返回"被显式赋值过"的字段。
# 这里构造 Item 时没有给 is_offer 赋值（用了默认值 None），
# 所以响应里不会出现 is_offer 这个键。
@app.get("/items/{item_id}/draft", response_model=Item,
         response_model_exclude_unset=True)
def get_item_draft(item_id: int):
    return Item(id=item_id, name="显示器", price=1299.0)


# response_model_exclude：把列出的字段从响应中排除。这里拿掉 price。
@app.get("/items/{item_id}/no-price", response_model=Item,
         response_model_exclude={"price"})
def get_item_no_price(item_id: int):
    return fake_items_db[item_id]


# response_model_include：响应只保留列出的字段。这里只返回 id 和 name。
@app.get("/items/{item_id}/summary", response_model=Item,
         response_model_include={"id", "name"})
def get_item_summary(item_id: int):
    return fake_items_db[item_id]


# ============ 演示 7：返回 dict 与返回模型对象的区别 ============
# 两个端点效果完全相同：只要声明了 response_model，校验与过滤都发生在
# "返回时"，与函数里返回的是 dict 还是模型对象无关。
@app.get("/users/{user_id}/v2", response_model=User)
def get_user_v2(user_id: int):
    user = fake_users_db[user_id]
    # 用普通字典返回同样的数据：password 照样会被过滤掉
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "password": user.password,
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8004)


# ============ 练习题 ============
# 练习 1：把 /ping 端点改成显式指定状态码 200，体会"不写也是 200，写了更明确"。
# 提示：在 @app.get 装饰器里加 status_code=status.HTTP_200_OK。
#
# 练习 2：为"图书"定义两个模型：Book（id、title、author、price）对外，
#        BookInDB 内部多一个 stock_note 字段；写 GET /books/{book_id}，
#        返回 BookInDB 实例并声明 response_model=Book，验证 stock_note 被过滤。
# 提示：仿照 User / UserInDB 的模式，BookInDB(Book) 继承即可。
#
# 练习 3：新增 POST /books 创建图书：请求体模型 BookCreate（title、author、
#        price、stock_note），状态码返回 201，响应模型用 Book 隐藏 stock_note。
# 提示：仿照 POST /users：先造新 id，再存 BookInDB，装饰器加
#        status_code=status.HTTP_201_CREATED。
#
# 练习 4：新增 GET /books/{book_id}/summary，用 response_model_include
#        只返回 title 和 author 两个字段。
# 提示：response_model_include={"title", "author"}，写在装饰器里。
#
# 练习 5（综合）：新增 POST /signup"注册用户"端点，一次用上本章多个知识点：
#         - 响应模型隐藏 password（response_model=User）；
#         - 状态码返回 201（status_code=status.HTTP_201_CREATED）；
#         - response_model_exclude_unset=True：客户端没传 is_active 时，
#           响应里不出现该字段（用 payload.model_fields_set 判断）。
# 提示：仿照 POST /users 写，注意"只把客户端显式传过的字段放进返回数据"。
