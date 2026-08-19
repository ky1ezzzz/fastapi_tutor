"""
第 1 章：环境搭建与第一个 API

本文件是课程的入门演示：创建 FastAPI 应用、定义最简单的 GET 接口，
并演示两种运行方式。

运行方式（任选其一）：
    1. 命令行（推荐，带自动重启）：
       uvicorn 01_hello_fastapi:app --reload --port 8001
    2. 直接运行本文件：
       python 01_hello_fastapi.py

启动后访问：
    http://127.0.0.1:8001/              根路径接口（返回 JSON）
    http://127.0.0.1:8001/docs          Swagger UI 交互式文档
    http://127.0.0.1:8001/redoc         ReDoc 文档
    http://127.0.0.1:8001/openapi.json  OpenAPI 规范（机器可读）
"""

from fastapi import FastAPI

# 创建 FastAPI 应用实例；title 会显示在 /docs 文档的标题栏
app = FastAPI(title="第 1 章：环境搭建与第一个 API")


# ============ 演示端点 1：根路径 ============
# @app.get("/") 表示：访问根路径 "/" 时，执行下面这个函数。
# 函数返回一个字典，FastAPI 会自动把它转换成 JSON 响应给浏览器。
@app.get("/")
def read_root():
    return {"message": "Hello, FastAPI!"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8001)


# ============ 练习题 ============
# 练习 1：新增一个 /hi 端点，访问时返回 {"message": "Hi, FastAPI!"}。
# 提示：模仿 read_root，用 @app.get("/hi") 装饰一个新函数。
#
# 练习 2：把根路径 "/" 的返回内容改成"欢迎来到 FastAPI 课程"的欢迎语
#        （保持返回 dict 即可）。
# 提示：只修改 read_root 里的 return 那一行。
#
# 练习 3：不要用 python 01_hello_fastapi.py，改用命令行方式启动服务，
#        并验证 /docs、/redoc、/openapi.json 三个地址都能打开。
# 提示：uvicorn 01_hello_fastapi:app --reload --port 8001，
#       注意带 :app，且要在 .py 文件所在目录执行。
#
# 练习 4（综合）：新增一个 /app-info 端点，返回包含 name、docs、version
#       三个键的字典，内容自拟（例如应用名、文档地址提示、版本号）。
# 提示：综合运用"@app.get 定义端点"与"返回多字段字典"两个知识点。
