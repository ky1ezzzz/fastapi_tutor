"""第 2 章：路径参数与查询参数

本文件演示本章全部知识点：
1. 路径参数的基础语法 {item_id}；
2. 路径参数的类型声明与自动转换/校验（int，传非数字返回 422）；
3. 路径参数的顺序与"路径冲突"（/users/me 必须写在 /users/{user_id} 之前）；
4. 查询参数：?q=xxx 语法、函数参数带默认值；
5. 可选查询参数：Optional[str] = None；
6. 查询参数类型转换：bool（"yes"/"1"/"true" 等值）与 float；
7. 多值查询参数：list[str]（?tags=a&tags=b）；
8. 用 str Enum 限定参数取值（sort 只能取 asc/desc）。

如何运行（先进入本文件所在目录）：
    python 02_path_query_params.py
或：
    uvicorn 02_path_query_params:app --reload

启动后浏览器打开 http://127.0.0.1:8002/docs 查看自动生成的交互式文档。
"""

from enum import Enum
from typing import Optional

from fastapi import FastAPI

app = FastAPI(title="第 2 章：路径参数与查询参数")


class SortOrder(str, Enum):
    """排序方式枚举：只允许 asc（升序）或 desc（降序）两种取值。"""

    asc = "asc"
    desc = "desc"


# ============ 1. 路径参数基础 + 类型转换/校验 ============
# URL 路径里用 {参数名} 挖一个"坑"，请求时对应位置的值会被填进来。
# 参数加上 ": int" 后，FastAPI 自动把字符串 "42" 转换成整数 42；
# 如果传了非数字（如 /items/abc），会在进入函数前返回 422 校验错误。
# 试试：/items/42   /items/abc
@app.get("/items/{item_id}")
def get_item(item_id: int):
    return {"item_id": item_id, "double": item_id * 2}


# ============ 2. 路径参数的顺序："路径冲突" ============
# /users/me 和 /users/{user_id} 都能匹配 /users/me 这个地址（都是两段）。
# FastAPI 从上到下匹配路径，先声明谁就归谁，所以固定路径必须写在动态路径之前；
# 如果顺序颠倒，/users/me 会被 {user_id} 吞掉，导致 422。
@app.get("/users/me")
def read_me():
    return {"user_id": "me", "message": "这是当前登录用户"}


@app.get("/users/{user_id}")
def read_user(user_id: int):
    return {"user_id": user_id, "message": "这是用户资料"}


# ============ 3. 查询参数基础：带默认值 ============
# 查询参数写在 URL 的 ? 后面：/search?q=python&page=2。
# 函数参数带默认值 -> 该查询参数可选；不带默认值 -> 必填。
# 试试：/search?q=python&page=2   /search
@app.get("/search")
def search(q: str = "", page: int = 1, size: int = 10):
    return {"q": q, "page": page, "size": size}


# ============ 3.5 必填查询参数：不带默认值 ============
# 函数参数不带默认值就是必填查询参数，漏传返回 422。
# 试试：/login?username=zhangsan   /login
@app.get("/login")
def login(username: str):
    return {"username": username, "message": f"欢迎回来，{username}！"}


# ============ 4. 可选查询参数：Optional[str] = None ============
# 有些参数"可传可不传"，用 Optional[str] = None 表达"没传就是 None"。
# Python 3.10+ 也可以写成 nickname: str | None = None。
# 试试：/profile   /profile?nickname=小明
@app.get("/profile")
def get_profile(nickname: Optional[str] = None):
    if nickname is None:
        nickname = "游客"
    return {"nickname": nickname}


# ============ 5. 查询参数类型转换：bool ============
# URL 里的参数都是字符串，FastAPI 按类型声明自动转换。
# bool 规则（不区分大小写）：true/1/yes/on/t/y -> True；false/0/no/off/f/n -> False；
# 其他字符串（如 abc）转换失败，返回 422。
# 试试：/stock?in_stock=true   /stock?in_stock=no   /stock?in_stock=abc
@app.get("/stock")
def check_stock(in_stock: bool = True):
    if in_stock:
        return {"in_stock": True, "message": "商品有货"}
    return {"in_stock": False, "message": "商品缺货"}


# ============ 6. 查询参数类型转换：float ============
# "1.5" -> 1.5；"2" 也能转成 2.0；传 "abc" 返回 422。
# 试试：/price?min_price=1.5&max_price=99.9   /price?min_price=abc
@app.get("/price")
def get_price(min_price: float = 0.0, max_price: float = 1000.0):
    return {"min_price": min_price, "max_price": max_price}


# ============ 7. 多值查询参数：list[str] ============
# 同一个参数名可以出现多次：?tags=python&tags=fastapi -> ["python", "fastapi"]。
# 注意：/tags 是一段路径，和两段的 /items/{item_id} 不冲突。
# 试试：/tags?tags=python&tags=fastapi&tags=python
@app.get("/tags")
def get_tags(tags: list[str] = []):
    return {"tags": tags, "tag_count": len(tags)}


# ============ 8. 用 str Enum 限定参数取值 ============
# 枚举类必须继承 str（写成 str, Enum），文档里才能正常显示可选值。
# 只允许 asc/desc，传其他值（如 random）返回 422。
# 试试：/sort?order=desc   /sort?order=random
@app.get("/sort")
def sort_items(order: SortOrder = SortOrder.asc):
    if order is SortOrder.asc:
        message = "按价格升序排列"
    else:
        message = "按价格降序排列"
    return {"order": order.value, "order_name": order.name, "message": message}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8002)


# ============ 练习题 ============
# 共 5 道，由易到难。请先独立完成，再看讲义《参考答案》一节。
#
# 练习 1：写一个 GET /square/{number} 端点，路径参数 number 声明为 int，
#         返回 {"number": ..., "square": number ** 2}。
# 提示：路径参数加 ": int" 类型声明，"/square/5" 中的 "5" 会自动变成整数。
#
# 练习 2：写一个 GET /greet 端点，查询参数 name 默认值为 "朋友"，
#         返回 {"message": "你好，{name}！"}。
# 提示：带默认值的函数参数就是可选查询参数；试试 /greet?name=小明。
#
# 练习 3：写一个 GET /delivery 端点：
#         必填查询参数 distance: float（配送距离，单位公里）；
#         可选查询参数 vip: bool = False（会员免运费）。
#         运费规则：vip 为 True 收 0 元；否则 distance <= 5 收 8 元，否则收 15 元。
# 提示：不带默认值的查询参数就是必填参数；访问 /delivery?distance=3.5&vip=yes，
#       观察 "yes" 是如何被转换成 True 的。
#
# 练习 4：写一个 GET /tags/stat 端点，查询参数 tags: list[str] = []，
#         返回去重后的标签列表与数量。
# 提示：访问 /tags/stat?tags=python&tags=fastapi&tags=python，
#       用 set() 去重、len() 统计数量。
#
# 练习 5（综合题）：把路径参数、查询参数、枚举组合在一个端点里。
#         写一个 GET /catalog/{category}/items 端点：
#         - 路径参数 category: str（商品分类）；
#         - 查询参数 min_price / max_price: float，默认 0.0 / 1000.0；
#         - 查询参数 sort: SortOrder = SortOrder.asc（排序方式，用本章枚举）；
#         - 查询参数 tags: list[str] = []（筛选标签）。
#         返回这些参数的值，并在 message 里说明按升序还是降序排列。
# 提示：把这些参数组合进一个函数签名即可；枚举取值用 sort.value；
#       参考端点：/sort；可访问 /catalog/手机/items?min_price=1000&sort=desc&tags=5G&tags=新品
