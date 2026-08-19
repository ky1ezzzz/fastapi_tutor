"""
第 13 章：部署（最小生产示例）

本文件演示生产环境部署的核心要素：
    1. 用 os.getenv 从环境变量读取配置（APP_NAME、DEBUG、SECRET_KEY），
       代码里给出默认值，生产环境用真实环境变量覆盖；
    2. / 端点返回应用信息；
    3. /health 健康检查端点，供负载均衡器 / 监控系统定期探测；
    4. /debug 受保护调试端点，DEBUG=false 时返回 403 拒绝访问。

运行方式（任选其一）：
    1. 本地开发（推荐，带自动重启）：
       uvicorn 13_deployment:app --reload --port 8013
    2. 直接运行本文件：
       python 13_deployment.py
    3. 模拟生产（多 worker、监听所有网卡；注意生产不要用 --reload）：
       uvicorn 13_deployment:app --host 0.0.0.0 --port 8000 --workers 4

启动后访问：
    http://127.0.0.1:8013/              应用信息
    http://127.0.0.1:8013/health        健康检查
    http://127.0.0.1:8013/debug         调试端点（DEBUG=false 时返回 403）
    http://127.0.0.1:8013/docs          Swagger UI 交互式文档
"""

import os

from fastapi import FastAPI, HTTPException

# ============ 环境变量配置（本章核心知识点） ============
# os.getenv(key, default)：读取环境变量，环境变量没设置时返回 default。
# 默认值让我们在开发时"零配置"就能跑起来；
# 但生产环境必须用真实环境变量覆盖，绝不能依赖代码里的默认值！
APP_NAME = os.getenv("APP_NAME", "FastAPI 课程示例应用")

# 环境变量的值都是字符串，所以要把 "true" 转成布尔值：
# "true"（不区分大小写）才算开启调试模式，其它一律视为 False。
DEBUG = os.getenv("DEBUG", "false").lower() == "true"

# 密钥绝不能写死在代码里！这里的默认值只是开发兜底，
# 生产环境必须通过环境变量传入真实的 SECRET_KEY。
SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-key-please-change-me")

# 创建 FastAPI 应用实例；title 里带上 APP_NAME，方便在文档里区分环境
app = FastAPI(title=f"第 13 章：部署（{APP_NAME}）")


# ============ 演示端点 1：/ 应用信息 ============
# 返回应用的基本信息，方便确认"我连到的是哪个服务、处于什么模式"。
@app.get("/")
def read_root():
    return {
        "app_name": APP_NAME,
        "version": "0.1.0",
        "debug": DEBUG,
        "message": "欢迎使用 FastAPI 课程示例应用",
    }


# ============ 演示端点 2：/health 健康检查 ============
# 负载均衡器、监控系统（如云平台的健康检查、Kubernetes 探针、
# UptimeRobot 等）会定期请求这个端点：只要应用还能处理请求，
# 就返回 {"status": "ok"}，表示"我还活着、可以接流量"。
# 详细说明见讲义 13.4 节。
@app.get("/health")
def health_check():
    return {"status": "ok"}


# ============ 演示端点 3：/debug 受保护调试端点 ============
# 生产环境必须关闭调试功能：DEBUG=false 时直接拒绝访问（403 Forbidden）。
# 这里用到了第 7 章学过的 HTTPException。
@app.get("/debug")
def debug_info():
    if not DEBUG:
        raise HTTPException(
            status_code=403,
            detail="调试接口未开放：请设置环境变量 DEBUG=true 后重启服务",
        )
    return {"debug": True, "message": "调试模式已开启，请勿在生产环境使用"}


if __name__ == "__main__":
    import uvicorn

    # 本地开发默认只监听 127.0.0.1；生产环境用命令行
    # --host 0.0.0.0 --workers 4 启动（见讲义 13.2 节）
    uvicorn.run(app, host="127.0.0.1", port=8013)


# ============ 练习题 ============
# 练习 1：新增一个 /version 端点，返回 {"version": "0.1.0"}，其中版本号
#        改为从环境变量 APP_VERSION 读取（默认值仍是 "0.1.0"）。
# 提示：先写 APP_VERSION = os.getenv("APP_VERSION", "0.1.0")，
#       再在端点函数里 return 它。
#
# 练习 2：修改 /health，让它额外返回一个 "app" 字段（值为 APP_NAME），
#        这样负载均衡器看到的健康检查结果里就带上了服务身份信息。
# 提示：把 return 的字典从 {"status": "ok"} 扩成两个键即可。
#
# 练习 3：新增 /env-status 端点：判断 SECRET_KEY 是否仍是默认值，
#        只返回布尔结果 {"using_default_secret": True/False}，
#        千万不要把密钥本身返回给客户端。
# 提示：把 SECRET_KEY 与默认字符串比较是否相等。
#
# 练习 4（综合）：综合运用"环境变量 + 健康检查 + HTTPException"三个知识点：
#        新增 /ready 就绪检查端点，从环境变量 READY（默认 "true"）读取，
#        值为 "true" 时返回 {"status": "ready"}，
#        否则抛 HTTPException(status_code=503)。
# 提示：READY = os.getenv("READY", "true").lower() == "true"，
#       再模仿 /debug 里 HTTPException 的写法；
#       503 表示"服务暂未就绪"，监控系统会据此把实例从负载均衡中摘除。
