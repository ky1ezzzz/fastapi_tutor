"""
第 5 章：依赖注入

本文件演示 FastAPI 的依赖注入（Dependency Injection）：
从"多个端点重复写公共参数"的问题出发，依次演示函数依赖、
类依赖、子依赖、依赖缓存、yield 依赖与全局依赖。

运行方式（任选其一）：
    1. 命令行（推荐，带自动重启）：
       uvicorn 05_dependencies:app --reload --port 8005
    2. 直接运行本文件：
       python 05_dependencies.py

启动后访问：
    http://127.0.0.1:8005/docs   Swagger UI 交互式文档
    演示端点：/old-search、/items/common、/items/search、/users/me、
              /cache-demo、/cache-off-demo、/orders/latest、/global-demo
"""

from fastapi import Depends, FastAPI, Header, HTTPException

# ============ 全局依赖（见讲义 5.8 节） ============
# 全局依赖会在"每一个"请求处理之前执行。这里用一个计数器演示"每个请求都跑一次"，
# 运行期间每收到一个请求，终端就会多打印一行【全局依赖】。
global_call_count = 0


def log_request():
    global global_call_count
    global_call_count += 1
    print(f"【全局依赖】第 {global_call_count} 次请求进入应用")
    return {"n": global_call_count}


# 创建应用时通过 dependencies 参数挂上全局依赖，它对所有端点生效
app = FastAPI(title="第 5 章：依赖注入", dependencies=[Depends(log_request)])


# ============ 演示 1：问题引出——重复的公共参数 ============
# 下面两个端点都要用到"搜索关键字 q、每页条数 limit、跳过条数 offset"，
# 于是不得不在每个端点里重复声明一遍；参数一多就非常啰嗦，还容易漏改。
@app.get("/old-search")
def old_search(q: str | None = None, limit: int = 10, offset: int = 0):
    """不使用依赖的写法：参数和过滤逻辑只能重复写。"""
    items = ["苹果", "香蕉", "橙子", "葡萄", "西瓜", "芒果"]
    matched = [x for x in items if q is None or q in x]
    return {"q": q, "limit": limit, "offset": offset, "结果": matched[offset : offset + limit]}


@app.get("/old-stats")
def old_stats(q: str | None = None, limit: int = 10, offset: int = 0):
    """另一个端点又要把这同样的三个参数重复一遍，将来改参数名会非常痛苦。"""
    items = ["苹果", "香蕉", "橙子", "葡萄", "西瓜", "芒果"]
    matched = [x for x in items if q is None or q in x]
    return {"匹配数量": len(matched), "参数": {"q": q, "limit": limit, "offset": offset}}


# ============ 演示 2：函数依赖（Depends 基本用法） ============
# 把公共参数封装成一个普通函数 common_params——它的写法和端点参数几乎一样；
# 端点里用 deps = Depends(common_params) 声明"我需要这个依赖"，
# FastAPI 会先执行 common_params，再把它的返回值传进端点。
def common_params(q: str | None = None, limit: int = 10, offset: int = 0):
    """公共查询参数依赖：返回一个包含三个参数的字典。"""
    return {"q": q, "limit": limit, "offset": offset}


@app.get("/items/common")
def read_items_common(deps: dict = Depends(common_params)):
    """端点参数里声明 deps = Depends(common_params)，返回值直接可用。"""
    items = ["苹果", "香蕉", "橙子", "葡萄", "西瓜", "芒果"]
    matched = [x for x in items if deps["q"] is None or deps["q"] in x]
    return {
        "本次使用的公共参数": deps,
        "过滤结果": matched[deps["offset"] : deps["offset"] + deps["limit"]],
    }


# ============ 演示 3：类依赖 ============
# 参数多的时候，用类来装更清晰：FastAPI 会像解析端点参数一样，
# 自动解析类 __init__ 里的字段（q、limit、offset 依然是查询参数）。
class CommonQueryParams:
    def __init__(self, q: str | None = None, limit: int = 10, offset: int = 0):
        self.q = q
        self.limit = limit
        self.offset = offset


@app.get("/items/search")
def search_items(params: CommonQueryParams = Depends(CommonQueryParams)):
    """类依赖：声明依赖时传类本身（不用加括号），用属性访问字段。"""
    items = ["苹果", "香蕉", "橙子", "葡萄", "西瓜", "芒果"]
    matched = [x for x in items if params.q is None or params.q in x]
    return {
        "q": params.q,
        "limit": params.limit,
        "offset": params.offset,
        "结果": matched[params.offset : params.offset + params.limit],
    }


# ============ 演示 4：依赖的依赖（子依赖） ============
# 一个依赖函数内部可以再 Depends 另一个依赖，形成"依赖链"。
# 这里 verify_token 负责校验请求头里的 token，get_current_user 依赖它，
# 拿到通过校验的 token 后再组装出"当前用户"。端点只声明最外层依赖即可。
def verify_token(x_token: str = Header(default="")):
    """子依赖：校验 token，不合法直接抛 401（第 7 章会系统讲解错误处理）。"""
    if x_token != "secret-token":
        raise HTTPException(status_code=401, detail="token 无效，请使用 secret-token")
    return x_token


def get_current_user(token: str = Depends(verify_token)):
    """父依赖：内部再 Depends(verify_token)，拿到校验后的 token。"""
    return {"username": "alice", "token": token}


@app.get("/users/me")
def read_users_me(user: dict = Depends(get_current_user)):
    """校验与组装由依赖链自动完成，端点只关心拿到 user。"""
    return {"当前用户": user}


# ============ 演示 5：依赖缓存 ============
# 同一个请求里，同一个依赖默认只执行一次（use_cache=True 为默认值），
# 即使它在多个地方被 Depends。request_log 记录每次依赖的执行，方便观察。
request_log: list[str] = []


def inner_dep():
    request_log.append("inner_dep")
    return {"name": "inner"}


def outer_dep(inner: dict = Depends(inner_dep)):
    request_log.append("outer_dep")
    return {"name": "outer", "inner": inner}


@app.get("/cache-demo")
def cache_demo(a: dict = Depends(outer_dep), b: dict = Depends(inner_dep)):
    """inner_dep 同时被 outer_dep 和端点声明，但一个请求里只执行一次。"""
    result = {
        "a": a,
        "b": b,
        "本次请求依赖执行记录": list(request_log),
        "说明": "inner_dep 只出现了一次：同一请求中同一依赖默认缓存（只执行一次）",
    }
    request_log.clear()  # 清空日志，方便下一次请求单独观察（仅演示用）
    return result


@app.get("/cache-off-demo")
def cache_off_demo(
    a: dict = Depends(outer_dep), b: dict = Depends(inner_dep, use_cache=False)
):
    """把 use_cache 设为 False，依赖每次声明都会重新执行。"""
    result = {
        "a": a,
        "b": b,
        "本次请求依赖执行记录": list(request_log),
        "说明": "inner_dep 出现了两次：use_cache=False 关闭了缓存",
    }
    request_log.clear()
    return result


# ============ 演示 6：yield 依赖 ============
# yield 之前的代码在请求处理前执行（初始化），yield 后面的代码在响应发送后执行（清理）。
# 打印会出现在服务器终端里。第 6 章数据库章节的 get_db（数据库会话）就是这种写法，
# 这里先打基础。
def db_session():
    print("【yield 依赖】开始：连接数据库……")
    yield {"session_id": "db-001", "status": "connected"}
    print("【yield 依赖】结束：关闭数据库连接……")


@app.get("/orders/latest")
def latest_order(session: dict = Depends(db_session)):
    """端点拿到 yield 出来的资源使用，响应返回后自动执行清理代码。"""
    return {"最新订单": {"id": 1, "goods": "苹果"}, "数据库会话": session}


# ============ 演示 7：全局依赖 ============
# app = FastAPI(dependencies=[Depends(log_request)]) 已在文件顶部创建应用时挂好，
# 它对所有端点（包括 /docs 页面本身）都生效，适合做全局鉴权、访问日志、限流等。
@app.get("/global-demo")
def global_demo():
    return {
        "message": "本端点没有声明任何依赖，但每次请求前都会先执行全局依赖 log_request",
        "全局依赖已累计执行": global_call_count,
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8005)


# ============ 练习题 ============
# 练习 1：封装一个函数依赖 verbose_params，接收查询参数 verbose: bool = False，
#         新建端点 /echo/verbose，声明 deps = Depends(verbose_params)，
#         返回 {"verbose": deps["verbose"]}。
# 提示：依赖函数写法与端点参数写法一致，返回字典；端点里用 deps["verbose"] 取值。
#
# 练习 2：把演示 3 的类依赖改一版：新建 CommonQueryParams2（字段仍为 q、limit、offset），
#         新建端点 /items/class-search，声明 params: CommonQueryParams2 = Depends(CommonQueryParams2)，
#         返回过滤后的水果列表与 params 的三个字段。
# 提示：类 __init__ 的参数就是查询参数；访问用 params.q / params.limit / params.offset。
#
# 练习 3：新建"登录态"子依赖链：verify_login 校验查询参数 password == "123456"
#         （校验失败抛 HTTPException(status_code=401, detail="密码错误")），
#         get_login_user 依赖 verify_login，返回 {"username": "bob"}；
#         新建端点 /profile，声明 user: dict = Depends(get_login_user) 并返回 user。
# 提示：父依赖内部写 def get_login_user(password: str = Depends(verify_login)): ...。
#
# 练习 4：用 yield 依赖封装一个"计时器"：进入时打印"开始计时"并 yield 当前时间
#         （from datetime import datetime；datetime.now() 得到当前时间），
#         退出时打印"计时结束"；新建端点 /timer，返回 yield 出来的时间。
# 提示：yield 前面是初始化，yield 后面是清理；返回 {"now": 时间} 即可。
#
# 练习 5（综合）：为"商品列表"端点做两个依赖：
#         1) 函数依赖 pagination_params（page: int = 1, page_size: int = 5），返回 dict；
#         2) 类依赖 AuthValidator，__init__ 接收 x_token: str = Header(default="")，
#            校验 x_token == "admin-token"，否则抛 HTTPException(status_code=401)；
#         新建端点 /products，同时声明 params: dict = Depends(pagination_params) 与
#         auth: AuthValidator = Depends(AuthValidator)，返回分页后的商品列表与鉴权信息。
# 提示：综合运用函数依赖、类依赖、Header、HTTPException；分页切片
#       items[(page - 1) * page_size : page * page_size]。
