"""
第 7 章：错误处理

本文件演示 FastAPI 中处理错误的完整套路：
    1. 复习常见 HTTP 状态码（200/400/401/403/404/422/500）；
    2. 用 HTTPException 抛出 404、400、401 等业务错误；
    3. 用 headers 参数给响应加自定义响应头（如 401 时的 WWW-Authenticate）；
    4. 自定义异常类 + @app.exception_handler 统一错误返回格式；
    5. 自定义 RequestValidationError 处理器，让 422 校验错误更友好；
    6. 用 @app.exception_handler(Exception) 做全局兜底，统一 500 格式。

运行方式（任选其一）：
    1. 命令行（推荐，带自动重启）：
       uvicorn 07_error_handling:app --reload --port 8007
    2. 直接运行本文件：
       python 07_error_handling.py

启动后访问：
    http://127.0.0.1:8007/docs    Swagger UI 交互式文档（强烈建议用它调试本章所有端点）
    端点清单见文件内各演示小节
"""

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

# 创建 FastAPI 应用实例；title 会显示在 /docs 文档的标题栏
app = FastAPI(title="第 7 章：错误处理")

# 模拟的"商品表"与"订单表"（第 6 章之后你可以在真实数据库里做同样的事，
# 本章用内存字典让例子专注在"错误处理"本身）
# 注意每个商品有 stock（库存）字段，后面的练习题会用到它
ITEMS = {
    1: {"name": "无线鼠标", "price": 99, "stock": 10},
    2: {"name": "机械键盘", "price": 299, "stock": 0},  # 机械键盘已售罄（库存 0）
}

ORDERS = {
    1001: {"item_id": 1, "quantity": 2, "total": 198},
    1002: {"item_id": 2, "quantity": 1, "total": 299},
}


# ============ 演示端点 1：状态码速查（知识点：常见 HTTP 状态码）============
# 这是一个"速查表"端点：输入状态码，返回它的名称与含义。
# 它本身是 200 成功响应；遇到不支持的码，就用 HTTPException 抛 400——
# 这顺便预告了下一小节的主角。
STATUS_CODE_INFO = {
    200: ("成功", "请求已成功处理，一切正常"),
    400: ("客户端错误", "请求本身有问题：参数缺失、格式错误或业务校验不通过"),
    401: ("未认证", "缺少或无效的认证信息（如 token 没带、token 过期）"),
    403: ("禁止访问", "已认证，但没有权限访问该资源"),
    404: ("资源不存在", "请求的路径或资源（如某个 id）找不到"),
    422: ("参数校验失败", "请求体/参数不符合接口定义的校验规则"),
    500: ("服务器内部错误", "服务器端发生了未预期的异常"),
}


@app.get("/status-codes/{code}")
def get_status_code_info(code: int):
    info = STATUS_CODE_INFO.get(code)
    if info is None:
        raise HTTPException(status_code=400, detail=f"暂不支持状态码 {code}")
    name, meaning = info
    return {"code": code, "name": name, "meaning": meaning}


# ============ 演示端点 2：HTTPException 抛 400（知识点：参数错误）============
# 查询关键字为空或太短时，是"请求本身有问题"→ 返回 400，而不是 404。
# 注意：静态路径 /items/search 必须定义在动态路径 /items/{item_id} 之前，
# 否则 "search" 会被当成 item_id 解析（转 int 失败 → 422），路由永远匹配不到这里。
@app.get("/items/search")
def search_items(keyword: str = ""):
    if len(keyword) < 2:
        raise HTTPException(status_code=400, detail="关键字不能为空且至少 2 个字符")
    result = {i: v for i, v in ITEMS.items() if keyword in v["name"]}
    return {"keyword": keyword, "count": len(result), "items": result}


# ============ 演示端点 3：HTTPException 抛 404（知识点：找不到资源）============
# 商品不存在是典型业务场景。用 HTTPException 抛出 404，
# FastAPI 会自动把它转成 {"detail": "..."} 的 JSON 响应。
@app.get("/items/{item_id}")
def get_item(item_id: int):
    item = ITEMS.get(item_id)
    if item is None:
        raise HTTPException(status_code=404, detail=f"商品 {item_id} 不存在")
    return {"item_id": item_id, **item}


# ============ 演示端点 4：headers 参数（知识点：自定义响应头）============
# 401 语义要求响应里带上 WWW-Authenticate 响应头，告诉客户端该用什么方式认证。
# HTTPException 的 headers 参数就是用来加自定义响应头的。
# （真实项目的令牌校验逻辑会在第 9 章学到，这里用固定字符串模拟。）
@app.get("/admin/dashboard")
def admin_dashboard(token: str = ""):
    if token != "secret-token":
        raise HTTPException(
            status_code=401,
            detail="未提供有效的认证令牌",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return {"message": "欢迎访问管理面板"}


# ============ 演示端点 5：自定义异常 + @app.exception_handler ============
# 当"404 找不到"这类错误散落在多个端点时，最好把它变成"业务异常"：
# 业务函数只负责 raise，响应的状态码和格式由专门的处理器统一决定。
class OrderNotFoundError(Exception):
    """自定义业务异常：订单不存在。"""

    def __init__(self, order_id: int):
        self.order_id = order_id  # 保存订单号，处理器可以读取它拼提示信息
        super().__init__(f"订单 {order_id} 不存在")


def get_order_or_raise(order_id: int) -> dict:
    """业务函数（最佳实践示范）：只负责"找到订单，找不到就抛异常"，
    完全不关心 HTTP 响应长什么样——那是处理器的事。"""
    order = ORDERS.get(order_id)
    if order is None:
        raise OrderNotFoundError(order_id)
    return order


@app.exception_handler(OrderNotFoundError)
async def order_not_found_handler(request: Request, exc: OrderNotFoundError) -> JSONResponse:
    """OrderNotFoundError 的专属处理器：统一返回 {"code", "message"} 格式。"""
    return JSONResponse(
        status_code=404,
        content={"code": "ORDER_NOT_FOUND", "message": f"订单 {exc.order_id} 不存在"},
    )


@app.get("/orders/{order_id}")
def get_order(order_id: int):
    order = get_order_or_raise(order_id)
    return {"order_id": order_id, **order}


# ============ 演示端点 6：RequestValidationError 自定义 422 ============
# 请求体校验失败时，FastAPI 默认返回机器可读但不够友好的 {"detail": [...]}。
# 我们注册一个自定义处理器，把错误整理成易读的字段级列表。
class OrderCreate(BaseModel):
    item_id: int
    quantity: int = Field(ge=1, le=99, description="购买数量，范围 1~99")
    coupon: str | None = Field(default=None, max_length=10, description="优惠券码（可选）")


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """把 Pydantic v2 的校验错误列表（exc.errors()）整理成友好格式。"""
    errors = []
    for err in exc.errors():
        # err["loc"] 是定位字段的元组，如 ('body', 'quantity')，拼成 "body.quantity"
        field = ".".join(str(part) for part in err["loc"])
        errors.append({"field": field, "message": err["msg"]})
    return JSONResponse(
        status_code=422,
        content={
            "code": "VALIDATION_ERROR",
            "message": "请求参数校验失败，请检查后重试",
            "errors": errors,
        },
    )


@app.post("/orders")
def create_order(order: OrderCreate):
    item = ITEMS.get(order.item_id)
    if item is None:
        raise HTTPException(status_code=404, detail=f"商品 {order.item_id} 不存在，无法下单")
    total = item["price"] * order.quantity
    new_id = max(ORDERS.keys()) + 1
    ORDERS[new_id] = {"item_id": order.item_id, "quantity": order.quantity, "total": total}
    return {"order_id": new_id, "total": total}


# ============ 演示端点 7：全局兜底（知识点：@app.exception_handler(Exception)）============
# 总会有一些"没想到"的异常。注册 Exception 处理器后，
# 任何没有被更具体处理器接住的异常，都会以统一 JSON 格式返回 500，
# 而不是把堆栈信息原样暴露给客户端。
# 注意匹配优先级：HTTPException > RequestValidationError > 自定义异常 > Exception，
# 越"具体"的处理器越优先，所以上面的处理器不受影响。
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    # 真实项目中这里应该用日志模块（如 logging）把 exc 记录下来，
    # 方便排查问题，但不要把堆栈细节返回给客户端。
    return JSONResponse(
        status_code=500,
        content={"code": "INTERNAL_SERVER_ERROR", "message": "服务器内部错误，请稍后重试"},
    )


@app.get("/crash")
def crash():
    # 故意抛一个没有专门处理的普通异常，演示全局兜底处理器
    raise RuntimeError("模拟一个服务器内部错误")


# ============ 业务中主动抛异常的最佳实践小结 ============
# 1. 不要吞异常：try/except 之后什么都不做（甚至返回假数据），会让错误"消失"，
#    调用方和排查者都无从下手；处理不了的异常就让框架兜底。
# 2. 业务代码只 raise，格式交给处理器：业务函数抛业务异常（如 OrderNotFoundError），
#    @app.exception_handler 统一决定状态码与返回体，格式处处一致。
# 3. 用正确的状态码表达失败：找不到资源用 404、参数不对用 400/422、
#    没权限用 403，而不是一律 200 + {"error": "..."}。
# 4. 记得兜底：注册 @app.exception_handler(Exception)，保证任何漏网的异常
#    都以统一 JSON 返回，绝不把堆栈暴露给客户端。


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8007)


# ============ 练习题 ============
# 练习 1：仿照 /items/{item_id}，新增优惠券查询端点 GET /coupons/{code}：
#         先准备一个优惠券字典（如 COUPONS = {"VIP50": 0.5, "NEW20": 0.2}），
#         优惠券不存在时用 HTTPException 返回 404。
# 提示：raise HTTPException(status_code=404, detail=...)；
#       字典的 .get(code) 拿不到时会返回 None，用 if 判断即可。
#
# 练习 2：给 /admin/dashboard 增加角色校验：新增查询参数 role（默认 "user"），
#         令牌正确但 role 不是 "admin" 时返回 403 禁止访问。
# 提示：HTTPException(status_code=403, detail="没有权限访问")；
#       两个 if 分别处理"未认证 401"与"无权限 403"。
#
# 练习 3：仿照 OrderNotFoundError，自定义 CouponNotFoundError 并注册处理器，
#         把练习 1 的 /coupons/{code} 改为抛自定义异常。
# 提示：class CouponNotFoundError(Exception) + @app.exception_handler(...)；
#       处理器里返回 {"code": "COUPON_NOT_FOUND", "message": ...}。
#
# 练习 4：自定义通用业务异常 BusinessError（带 code 与 message 两个属性），
#         注册处理器（状态码 400，返回 {"code": ..., "message": ...}）；
#         然后在 create_order 中检查库存：quantity 超过商品 stock 时抛 BusinessError。
# 提示：class BusinessError(Exception) 的 __init__ 接收 (self, code, message)；
#       ITEMS 里每个商品都有 stock 字段，注意先取到商品再比较。
#
# 练习 5（综合）：在现有代码基础上完成一个"订单查询"综合应用：
#        (1) 新增 GET /orders/summary：返回订单总数 total_orders、总金额 total_amount、
#           总件数 total_quantity（用 len 和 sum 即可）；
#        (2) 新增 DELETE /orders/{order_id}：订单不存在时抛 OrderNotFoundError
#           （复用已有处理器），删除成功返回 {"message": "订单 xx 已删除"}；
#        (3) 运行后分别验证三类错误"各归其位"：
#           POST /orders 传 {"item_id": 1, "quantity": 0} → 自定义 422 格式；
#           GET /orders/9999 → 自定义 404 格式；
#           GET /crash → 统一 500 格式。
# 提示：综合运用"自定义异常 + 422 处理器 + 全局兜底"三个知识点；
#       删除端点用 @app.delete 装饰器；
#       /orders/summary 是静态路径，要放在 /orders/{order_id} 之前定义，
#       否则 "summary" 会被当成 order_id 解析（见演示端点 2 的注释）。
