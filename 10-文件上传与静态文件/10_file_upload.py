"""第 10 章：文件上传与静态文件

本文件演示：
- 文件上传原理：multipart/form-data 编码（需要 python-multipart 依赖）
- 单个文件上传：UploadFile + File()，await file.read() 异步读取
- 保存文件到磁盘：异步读取 + open(path, "wb") 写入
- 文件名安全：os.path.basename 防止路径穿越
- 多文件上传：list[UploadFile] = File(...)
- 表单字段与文件同时上传：Form + File
- 文件校验：Content-Type 白名单 + 大小限制（400 / 413）
- 挂载静态文件：StaticFiles + os.makedirs 自动创建目录

运行方式：
    python 10_file_upload.py
    或
    uvicorn 10_file_upload:app --reload
然后打开 http://127.0.0.1:8010/docs 查看交互式文档（可在页面里直接上传文件调试）。

依赖说明：代码里不需要 import python-multipart，但 FastAPI 解析 multipart 请求
时必须在环境中安装它，请先执行：pip install python-multipart
"""
import os

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.staticfiles import StaticFiles

app = FastAPI(title="第 10 章：文件上传与静态文件")


# ============ 准备工作：创建目录 + 全局常量 ============
# UPLOAD_DIR：上传文件保存目录；STATIC_DIR：静态目录（会被挂载到 /static）。
# StaticFiles 要求挂载的目录必须存在，所以用 os.makedirs 自动创建；
# exist_ok=True 表示"目录已存在也不报错"，可以放心重复执行。
UPLOAD_DIR = "uploads"
STATIC_DIR = "static"
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(STATIC_DIR, exist_ok=True)

MAX_FILE_SIZE = 1 * 1024 * 1024  # 1MB：供 10.6 节的大小校验演示使用


# ============ 10.2 单个文件上传：UploadFile + File() ============
@app.post("/upload/single")
async def upload_single(file: UploadFile = File(...)):
    """上传单个文件：读取内容并保存到磁盘

    - File(...)：声明该参数来自 multipart 请求体的文件字段，必填；
    - UploadFile 提供 filename / content_type / file 等属性；
    - await file.read() 异步读取全部内容（字节）。
    """
    content = await file.read()
    # 文件名安全：os.path.basename 只取文件名最后一段，
    # 防止客户端传 "../../evil.txt" 之类的路径把文件写到目录之外（路径穿越）。
    save_path = os.path.join(UPLOAD_DIR, os.path.basename(file.filename))
    with open(save_path, "wb") as f:   # "wb" = 二进制写模式，写图片等二进制文件必须带 b
        f.write(content)
    return {
        "filename": file.filename,
        "content_type": file.content_type,
        "size": len(content),
        "saved_to": save_path,
    }


# ============ 10.4 多文件上传：list[UploadFile] = File(...) ============
@app.post("/upload/multiple")
async def upload_multiple(files: list[UploadFile] = File(...)):
    """一次上传多个文件：参数类型是 list[UploadFile]，逐个保存并统计"""
    results = []
    for file in files:
        content = await file.read()
        save_path = os.path.join(UPLOAD_DIR, os.path.basename(file.filename))
        with open(save_path, "wb") as f:
            f.write(content)
        results.append({"filename": file.filename, "size": len(content)})
    return {"count": len(results), "files": results}


# ============ 10.5 表单字段与文件同时上传：Form + File ============
@app.post("/upload/with-form")
async def upload_with_form(
    username: str = Form(...),       # 普通文本字段（必填），来自 multipart 的文本部分
    note: str = Form(""),            # 普通文本字段（可选），默认空字符串
    file: UploadFile = File(...),    # 文件字段，来自 multipart 的文件部分
):
    """表单字段和文件一起提交：FastAPI 自动分流 Form 参数与 File 参数"""
    content = await file.read()
    save_path = os.path.join(UPLOAD_DIR, os.path.basename(file.filename))
    with open(save_path, "wb") as f:
        f.write(content)
    return {
        "username": username,
        "note": note,
        "file": file.filename,
        "size": len(content),
    }


# ============ 10.6 文件校验：Content-Type + 大小限制 ============
@app.post("/upload/validate")
async def upload_validate(file: UploadFile = File(...)):
    """先校验再保存：类型不合法返回 400，超过大小限制返回 413"""
    allowed = {"image/jpeg", "image/png"}
    if file.content_type not in allowed:
        raise HTTPException(
            status_code=400,
            detail=f"不支持的文件类型：{file.content_type}，仅允许 {allowed}",
        )
    content = await file.read()
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail="文件过大，最大允许 1MB")
    save_path = os.path.join(UPLOAD_DIR, os.path.basename(file.filename))
    with open(save_path, "wb") as f:
        f.write(content)
    return {"filename": file.filename, "size": len(content), "saved_to": save_path}


# ============ 10.7 挂载静态文件：StaticFiles ============
# app.mount 把 STATIC_DIR 目录整体挂载到 /static 前缀下，
# 之后访问 http://127.0.0.1:8010/static/<文件名> 就能拿到目录里的文件。
# 挂载目录必须存在，顶部已用 os.makedirs 自动创建。
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


# ============ 首页：接口清单（便于对照学习本章内容） ============
@app.get("/")
def index():
    """返回本章接口清单"""
    return {
        "message": "第 10 章：文件上传与静态文件",
        "endpoints": [
            "POST /upload/single      单个文件上传并保存",
            "POST /upload/multiple    多文件上传（list[UploadFile]）",
            "POST /upload/with-form   表单字段 + 文件同时上传",
            "POST /upload/validate    文件校验：Content-Type + 大小限制",
            "GET  /static/...         静态文件访问（挂载目录里的文件）",
        ],
        "docs": "http://127.0.0.1:8010/docs",
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8010)


# ============ 练习题（共 4 道，由易到难，先自己动手做再看讲义参考答案） ============
#
# 练习 1（入门）：新增端点 POST /upload/info，读取上传文件内容，
#     只返回文件名和字节大小，不保存到磁盘。
#     提示：await file.read() 拿到字节后 len(content) 就是大小；
#           不做 open(...) 写文件那一步即可。
#
# 练习 2（入门）：给 POST /upload/multiple 加上"一次最多 3 个文件"的限制，
#     超过返回 400。
#     提示：先 len(files) 判断数量，超限就
#           raise HTTPException(status_code=400, ...)。
#
# 练习 3（进阶）：新增端点 POST /upload/count-lines，接收 text/plain 文本文件，
#     返回它的行数；Content-Type 不是 text/plain 时返回 400。
#     提示：content.decode("utf-8") 把字节转成字符串，
#           再用 splitlines() 按行拆分，len() 即得行数。
#
# 练习 4（综合题）：实现"用户头像上传"端点 POST /upload/avatar：
#     只允许 image/jpeg / image/png，大小不超过 1MB（用 MAX_FILE_SIZE），
#     保存到 static/avatars/ 目录，返回 {"url": "/static/avatars/<文件名>"}。
#     提示：综合运用 Content-Type 校验、大小校验、os.makedirs 建子目录、
#           os.path.basename 安全文件名、写文件；返回的 url 拼上已挂载的
#           /static 前缀，浏览器打开该 url 即可看到图片。
