"""
第 3 章：请求体与 Pydantic 模型

本文件演示请求体（Request Body）与 Pydantic 模型的核心知识点：
    1. 为什么需要请求体；GET 与 POST 的语义区别；
    2. 用 Pydantic 模型声明请求体结构（class Item(BaseModel)，
       字段类型声明 str / int / float / bool）；
    3. 自动校验：字段类型错误或缺必填字段时返回 422；
    4. 可选字段与默认值（Optional[str] = None、默认值）；
    5. Field 约束：min_length / max_length、ge / le / gt / lt、pattern 正则；
    6. 请求体 + 路径参数 + 查询参数三者同时使用；
    7. 嵌套模型（子模型，例如订单里包含商品列表）；
    8. Pydantic v2 自定义校验：field_validator 与 model_validator 各演示一个例子。

运行方式（任选其一）：
    1. 命令行（推荐，带自动重启）：
       uvicorn 03_request_body_pydantic:app --reload --port 8003
    2. 直接运行本文件：
       python 03_request_body_pydantic.py

启动后访问：
    http://127.0.0.1:8003/              欢迎信息（GET 取数据）
    http://127.0.0.1:8003/docs          Swagger UI 交互式文档
    （强烈建议在 /docs 里点 "Try it out" 发 POST / PUT 请求，
      能直观地看到校验失败时的 422 响应）

演示端点一览：
    GET  /                  欢迎信息（GET 取数据）
    GET  /items             返回已有的商品列表（GET 取数据）
    POST /items             请求体为 Item 模型：自动校验，类型错误/缺字段返回 422
    POST /reviews           可选字段与默认值（Optional[str] = None、默认值）
    POST /products          带 Field 约束的 Product 模型
    PUT  /items/{item_id}   路径参数 + 查询参数 + 请求体三合一
    POST /orders            嵌套模型 Order（内含商品列表）
    POST /users             field_validator + model_validator 自定义校验
"""

from typing import List, Optional

from fastapi import FastAPI
from pydantic import BaseModel, Field, field_validator, model_validator

app = FastAPI(title="第 3 章：请求体与 Pydantic 模型")


# ============ 知识点 1：GET 与 POST 的语义区别 ============
# GET：向服务器"取"数据，不改变服务器上的数据（无副作用），
#      参数一般放在路径或查询字符串（URL）里，不适合携带复杂数据。
# POST：向服务器"提交"数据（如创建资源），数据通常放在请求体（Body）里。
@app.get("/")
def read_root():
    return {"message": "欢迎来到第 3 章！GET 取数据，POST 提交数据。"}


# 演示"GET 取数据"：返回服务器上已有的数据，根本用不到请求体。
@app.get("/items")
def list_items():
    return [
        {"name": "咖啡", "price": 25.0},
        {"name": "蛋糕", "price": 18.5},
    ]


# ============ 知识点 2：定义 Pydantic 模型 ============
# 请求体的结构用 Pydantic 模型描述：class XXX(BaseModel)，
# 类属性就是字段，冒号后面写类型声明（str / int / float / bool 等）。
class Item(BaseModel):
    name: str              # 必填字段：类型是 str
    price: float           # 必填字段：类型是 float
    is_offer: bool = False # 有默认值 → 请求体里可以省略（知识点 4）


# ============ 知识点 3：自动校验与 422 ============
# 把模型直接作为端点函数的参数，FastAPI 就会自动做三件事：
#   1. 要求请求体必须是一个 JSON 对象；
#   2. 按字段类型逐个校验（必要时还会做类型转换）；
#   3. 类型错误或缺必填字段时，返回 422（Unprocessable Entity，无法处理实体）。
# 422 的响应体结构是 {"detail": [...]}：detail 是数组，每个元素描述一处问题，
# 其中 loc 指明出错位置，例如 ["body", "name"] 表示"请求体里的 name 字段"。
@app.post("/items")
def create_item(item: Item):
    return {"ok": True, "item": item}


# ============ 知识点 4：可选字段与默认值 ============
# 两种让字段"可省略"的常见写法：
#   1. 直接给默认值：rating: int = 5，省略时取 5；
#   2. Optional[str] = None：表示"可以是 str，也可以是 None"，
#      配合默认值 None 就是最标准的"可选字段"写法。
class ProductReview(BaseModel):
    product_name: str
    rating: int = 5                # 默认值：请求体里省略时取 5
    comment: Optional[str] = None  # 可选字段：省略时取 None


@app.post("/reviews")
def create_review(review: ProductReview):
    return {"ok": True, "review": review}


# ============ 知识点 5：Field 约束 ============
# Field() 用来给字段加约束：第一个参数是默认值，...（省略号）表示"必填、无默认值"。
#   字符串约束：min_length / max_length；
#   数字约束：ge（>=）、le（<=）、gt（>）、lt（<）；
#   正则约束：pattern（Pydantic v2 直接写正则字符串即可）。
class Product(BaseModel):
    name: str = Field(..., min_length=2, max_length=50, description="商品名，2~50 个字符")
    price: float = Field(..., gt=0, le=10000, description="单价，大于 0 且不超过 10000")
    stock: int = Field(..., ge=0, le=9999, description="库存，0~9999")
    code: str = Field(..., pattern=r"^P-\d{4}$", description="商品编码，形如 P-0001")


@app.post("/products")
def create_product(product: Product):
    return {"ok": True, "product": product}


# ============ 知识点 6：请求体 + 路径参数 + 查询参数三合一 ============
# FastAPI 靠"参数的类型和名字"区分三者，与参数的书写顺序无关：
#   - 参数名与路径中的 {占位符} 一致              → 路径参数（如 item_id）
#   - 参数类型是 Pydantic 模型（BaseModel 子类）    → 请求体（如 item）
#   - 其余简单类型参数（int / str / bool 等）       → 查询参数（如 q）
# 唯一要遵守的是 Python 语法本身：带默认值的参数必须写在无默认值参数的后面。
@app.put("/items/{item_id}")
def update_item(item_id: int, item: Item, q: Optional[str] = None):
    return {
        "item_id": item_id,  # 来自路径
        "item": item,        # 来自请求体
        "q": q,              # 来自查询参数（省略时为 None）
    }


# ============ 知识点 7：嵌套模型 ============
# 模型字段的类型可以是"另一个模型"，也可以是"模型列表"（List[子模型]），
# 子模型里的字段同样会被自动校验，用法与普通字段完全一致。
class OrderItem(BaseModel):
    product_name: str = Field(..., min_length=1, max_length=50)
    quantity: int = Field(..., gt=0)
    unit_price: float = Field(..., gt=0)


class Order(BaseModel):
    order_no: str
    customer: str
    items: List[OrderItem]       # 子模型列表：请求体里对应一个 JSON 数组
    remark: Optional[str] = None # 可选字段


@app.post("/orders")
def create_order(order: Order):
    # 子模型的数据可以直接访问：这里计算订单总价
    total = sum(item.quantity * item.unit_price for item in order.items)
    return {
        "order_no": order.order_no,
        "customer": order.customer,
        "item_count": len(order.items),
        "total": total,
    }


# ============ 知识点 8：Pydantic v2 自定义校验 ============
# field_validator：校验"单个字段"。装饰器参数是字段名（可写多个），
#   方法用 @classmethod 声明，参数 v 就是该字段的值；不通过就 raise ValueError。
# model_validator(mode="after")：整个模型构造完成后执行，
#   适合校验"多个字段之间的关系"（比如两次输入的密码是否一致）。
# 无论哪种 validator，抛出的 ValueError 都会被 Pydantic 收集，
# 最终由 FastAPI 统一转成 422 响应返回给客户端。
class User(BaseModel):
    username: str = Field(..., min_length=3, max_length=20)
    password: str = Field(..., min_length=6)
    confirm_password: str = Field(..., min_length=6)

    @field_validator("username")
    @classmethod
    def username_no_space(cls, v: str) -> str:
        if " " in v:
            raise ValueError("用户名不能包含空格")
        return v

    @model_validator(mode="after")
    def passwords_match(self):
        if self.password != self.confirm_password:
            raise ValueError("两次输入的密码不一致")
        return self


@app.post("/users")
def create_user(user: User):
    return {"ok": True, "username": user.username}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8003)


# ============ 练习题 ============
# 练习 1（给字段加约束）：定义一个 Book 模型——title 为必填字符串且长度 1~100；
#       pages 为必填整数且 1 <= pages <= 10000；isbn 为必填字符串，
#       必须匹配正则 ^ISBN-\d{5}$。再写一个 POST /books 端点，
#       直接返回 {"ok": True, "book": book}。
# 提示：Field(...) 的第一个参数是默认值，... 表示"必填"；
#       字符串用 min_length / max_length / pattern，整数用 ge / le。
#
# 练习 2（请求体 + 路径参数 + 查询参数）：写一个 PUT /cart/{user_id} 端点：
#       路径参数 user_id 是 int；查询参数 coupon 是可选的 str；
#       请求体是 CartItem 模型（product_name: str、quantity: int = 1、
#       note: Optional[str] = None）。返回包含 user_id、coupon、cart_item 的字典。
# 提示：函数参数按"路径参数 → 请求体 → 查询参数"排列即可，
#       FastAPI 靠类型区分，查询参数给默认值 None 就是可选。
#
# 练习 3（嵌套模型）：定义 Student 模型（name: str、score: float = 0），
#       再定义 Classroom 模型（class_name: str、students: List[Student]）。
#       写 POST /classrooms 端点，返回班级名和学生人数。
# 提示：字段类型写 List[Student]；用 len(classroom.students) 取人数。
#
# 练习 4（自定义校验）：定义 RegisterForm 模型（email: str、age: int、
#       role: str、admin_code: Optional[str] = None）：
#       用 field_validator 校验 email 必须包含 "@"；
#       用 model_validator(mode="after") 校验 role 为 "admin" 时必须提供 admin_code。
#       写 POST /register 端点，返回 {"ok": True, "email": form.email}。
# 提示：field_validator 用 @classmethod，参数 v 是字段值，不过关 raise ValueError；
#       model_validator 里通过 self.role / self.admin_code 访问字段。
#
# 练习 5（综合题 · 下单）：写一个"下单"端点 POST /orders/{customer_id}/checkout：
#       - 路径参数 customer_id: int；
#       - 查询参数 coupon: Optional[str] = None；
#       - 请求体 CheckoutOrder：items: List[CheckoutItem]（product_name、
#         quantity > 0、unit_price > 0）、address: str（min_length=5），
#         并用 model_validator 校验 items 不能为空；
#       - 返回商品数量、总价、应付金额：coupon 为 "SAVE10" 时打九折，否则不打折。
# 提示：综合运用 Field 约束、嵌套模型、model_validator、路径参数、查询参数、
#       请求体；打折逻辑写一个普通 if 语句即可。
