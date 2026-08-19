"""
第 8 章：中间件与 CORS

本文件演示：
    1. 用 @app.middleware("http") 自定义三个中间件：
       计时中间件、日志中间件、自定义响应头中间件；
    2. 用 CORSMiddleware 配置跨域访问（CORS）；
    3. 四个演示端点（含一个模拟慢请求的 /slow，方便观察计时）。

运行方式（任选其一）：
    1. 命令行（推荐，带自动重启）：
       uvicorn 08_middleware_cors:app --reload --port 8008
    2. 直接运行本文件：
       python 08_middleware_cors.py

启动后访问：
    http://127.0.0.1:8008/               根路径
    http://127.0.0.1:8008/hello/fastapi  路径参数打招呼
    http://127.0.0.1:8008/items          返回一组数据
    http://127.0.0.1:8008/slow           模拟慢请求（观察计时中间件）
    http://127.0.0.1:8008/docs           Swagger UI（中间件对它也生效）

观察中间件与 CORS 效果：
    - 终端会打印 [计时] 与 [日志] 两行日志；
    - 用 curl 查看响应头里的 X-Process-Time、X-Course 等自定义头：
        curl -i http://127.0.0.1:8008/
    - 带 Origin 头模拟跨域（浏览器效果）：
        curl -i -H "Origin: http://localhost:5173" http://127.0.0.1:8008/hello/fastapi
    - 用 OPTIONS 模拟"预检请求"：
        curl -i -X OPTIONS -H "Origin: http://localhost:5173" \
             -H "Access-Control-Request-Method: POST" \
             -H "Access-Control-Request-Headers: Content-Type" \
             http://127.0.0.1:8008/items
"""

import logging
import time

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

# 配置日志：日志中间件会用它打印访问日志（比 print 更适合控制格式与级别）
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("middleware-demo")

app = FastAPI(title="第 8 章：中间件与 CORS")


# ============ 中间件 1：计时中间件 ============
# 记录每个请求从进入到响应完成的耗时：
# 1) 在 call_next 之前记下开始时间；
# 2) await call_next(request) 把请求交给下一层处理；
# 3) 拿到 response 后计算耗时，写进响应头 X-Process-Time，并打印到终端。
@app.middleware("http")
async def timing_middleware(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    elapsed = time.perf_counter() - start
    response.headers["X-Process-Time"] = f"{elapsed:.4f}s"
    print(f"[计时] {request.method} {request.url.path} 耗时 {elapsed:.4f}s", flush=True)
    return response


# ============ 中间件 2：日志中间件 ============
# 打印每个请求的访问日志：客户端 IP、方法、路径、最终状态码。
# request.client 在代理环境下可能为 None，用 if 表达式兜底。
@app.middleware("http")
async def logging_middleware(request: Request, call_next):
    response = await call_next(request)
    logger.info(
        "%s %s %s -> %s",
        request.client.host if request.client else "unknown",
        request.method,
        request.url.path,
        response.status_code,
    )
    return response


# ============ 中间件 3：自定义响应头中间件 ============
# 给所有响应统一加上自定义响应头，例如标识应用名、版本号、所属课程。
@app.middleware("http")
async def custom_header_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Course"] = "FastAPI 从 0 到 1"
    response.headers["X-Chapter"] = "08-中间件与CORS"
    return response


# ============ CORS 配置 ============
# CORSMiddleware 是 FastAPI（Starlette）自带的类，用 app.add_middleware 注册。
# allow_origins 填"前端开发服务器"的地址：
#   - Vite 开发服务器默认端口是 5173；
#   - 其他前端项目可能用 3000。
# 注意：localhost 与 127.0.0.1 在浏览器眼里是不同的"源"，所以要两个都写上。
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://localhost:3000",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,  # 允许携带 Cookie 等凭证（注意：不能与 allow_origins=["*"] 同时用）
    allow_methods=["*"],     # 允许所有 HTTP 方法
    allow_headers=["*"],     # 允许所有自定义请求头
)


# ============ 演示端点 1：根路径 ============
@app.get("/")
def read_root():
    return {"message": "第 8 章：中间件与 CORS 演示应用"}


# ============ 演示端点 2：路径参数 ============
# 第 2 章学过的路径参数：/hello/{name} 里的 {name} 会作为参数传入函数。
@app.get("/hello/{name}")
def say_hello(name: str):
    return {"message": f"你好，{name}！这是被三个中间件加工过的响应。"}


# ============ 演示端点 3：返回一组数据 ============
# 用 curl 带 Origin 头访问它，或直接看 /docs 里跨域测试的结果。
@app.get("/items")
def list_items():
    return [
        {"id": 1, "name": "笔记本", "price": 5999},
        {"id": 2, "name": "鼠标", "price": 99},
        {"id": 3, "name": "键盘", "price": 299},
    ]


# ============ 演示端点 4：模拟慢请求 ============
# 故意 sleep 1 秒，方便观察计时中间件打印的耗时和 X-Process-Time 响应头。
@app.get("/slow")
def slow_endpoint():
    time.sleep(1)
    return {"message": "这个接口故意慢了一秒，看看终端里计时中间件的输出吧"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8008)


# ============ 练习题 ============
# 练习 1：写一个"请求计数"中间件：用全局变量统计应用收到的请求总数，
#         每次请求打印"第 N 个请求"，并通过响应头 X-Request-Count 返回当前计数。
# 提示：count = 0 定义在模块顶层；中间件里用 global count 修改；
#       response.headers["X-Request-Count"] = str(count)。
#
# 练习 2：写一个"路径过滤"中间件：只对路径以 /api 开头的请求添加
#         响应头 X-Api-Version: v1，其他路径不处理。
# 提示：用 request.url.path.startswith("/api") 判断；
#       不满足条件时直接 return await call_next(request)。
#
# 练习 3：写一个"维护模式"中间件：定义全局变量 MAINTENANCE = False，
#         当它为 True 时，所有请求直接返回 503 + {"detail": "系统维护中，请稍后再试"}，
#         不再调用 call_next。
# 提示：from fastapi.responses import JSONResponse；在中间件里提前 return JSONResponse(...)。
#
# 练习 4：修改本文件的 CORS 配置：只允许 http://localhost:3000 一个来源，
#         然后分别用 "Origin: http://localhost:3000" 与 "Origin: http://localhost:5173"
#         发起带 Origin 的 curl 请求，对比响应头里 Access-Control-Allow-Origin 的差异。
# 提示：只改 allow_origins 列表即可；未被允许的来源不会出现在
#       Access-Control-Allow-Origin 响应头里（浏览器会因此拦截）。
#
# 练习 5（综合）：从零写一个完整的小应用：包含三个中间件
#         （计时 + 日志 + 自定义响应头）并配置好 CORS（允许 http://localhost:5173），
#         至少提供两个端点（如 / 和一个带路径参数的 /echo/{text}）。
# 提示：把本文件上面的中间件与 CORS 配置"搬"进新文件（端口可另选，如 8009），
#       再定义端点即可；启动后用 curl -i 观察自定义响应头与 CORS 头。
