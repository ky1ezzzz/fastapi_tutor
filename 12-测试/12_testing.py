"""
第 12 章：测试

本文件同时包含三部分：
    1. 一个小型的"待办事项"API（内存列表 + 可替换的依赖）；
    2. 用 pytest + TestClient 编写的自动化测试（为课程方便与 app 写在
       同一个文件里；真实项目中测试通常放在独立的 tests/ 目录，见讲义 12.8）；
    3. 文件底部的练习题。

运行方式：
    1. 启动服务（可选——跑测试不需要启动服务器，TestClient 在进程内模拟请求）：
       python 12_testing.py
       或 uvicorn 12_testing:app --reload --port 8012
    2. 运行测试（本章重点，在 12-测试 目录下执行）：
       python -m pytest 12_testing.py -v

启动后访问：
    http://127.0.0.1:8012/todos         GET   待办列表
    http://127.0.0.1:8012/todos/1      GET   单个待办
    http://127.0.0.1:8012/docs         Swagger UI（可手动调试）
"""

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field

# ---------- 全局状态：内存"数据库" ----------
# 真实项目里这里是数据库表；本课程用内存列表模拟。
todos_db: list[dict] = []


# ---------- lifespan：startup / shutdown 事件 ----------
# 这是"为什么测试要用 with TestClient(app)"的关键：
# 只有进入 with 块，下面的启动代码才会执行。
@asynccontextmanager
async def lifespan(app: FastAPI):
    # 启动时执行（startup）：真实项目里在这里连接数据库、自动建表；
    # 这里把初始待办数据写进内存列表。
    global todos_db
    todos_db = [
        {"id": 1, "title": "学习 FastAPI 基础", "done": False},
        {"id": 2, "title": "完成测试章节练习", "done": False},
    ]
    print("应用启动：初始化待办数据")
    yield
    # 关闭时执行（shutdown）：真实项目里在这里关闭数据库连接、释放资源
    print("应用关闭：清理资源")


app = FastAPI(title="第 12 章：测试", lifespan=lifespan)


# ---------- 可替换的依赖 ----------
# 真实项目里这个依赖通常是"打开数据库会话"；
# 测试时用 app.dependency_overrides 把它替换成假数据（见下面的测试）。
def get_todo_store() -> list[dict]:
    """返回内存中的待办列表。"""
    return todos_db


# ============ 演示端点 1：GET 待办列表 ============
@app.get("/todos")
def list_todos(store: list = Depends(get_todo_store)):
    """返回全部待办。"""
    return store


# ============ 演示端点 2：GET 单个待办 ============
@app.get("/todos/{todo_id}")
def get_todo(todo_id: int, store: list = Depends(get_todo_store)):
    """按 id 查询单个待办；不存在时返回 404。"""
    for todo in store:
        if todo["id"] == todo_id:
            return todo
    raise HTTPException(status_code=404, detail=f"待办 {todo_id} 不存在")


# ============ 演示端点 3：POST 创建待办 ============
class TodoCreate(BaseModel):
    title: str = Field(min_length=1, description="待办标题，不能为空")
    done: bool = False


@app.post("/todos", status_code=201)
def create_todo(payload: TodoCreate, store: list = Depends(get_todo_store)):
    """创建一条待办，返回 201 和新建的完整数据。"""
    # id 取"当前 store 中最大的 id + 1"，
    # 这样依赖被替换成假数据后 id 计算逻辑依然正确
    todo_id = max((t["id"] for t in store), default=0) + 1
    todo = {"id": todo_id, "title": payload.title, "done": payload.done}
    store.append(todo)
    return todo


# ============ 演示端点 4：DELETE 删除待办 ============
@app.delete("/todos/{todo_id}")
def delete_todo(todo_id: int, store: list = Depends(get_todo_store)):
    """删除一条待办，返回被删数据；不存在时返回 404。"""
    for i, todo in enumerate(store):
        if todo["id"] == todo_id:
            return store.pop(i)
    raise HTTPException(status_code=404, detail=f"待办 {todo_id} 不存在")


# ============ 测试 ============
# 运行方式：python -m pytest 12_testing.py -v（在 12-测试 目录下执行）
# pytest 会自动收集本文件中所有 test_ 开头的函数。
#
# 注意：每个 with TestClient(app) 块都会重新触发 startup 事件，
# 把 todos_db 重置回初始数据，所以每个测试拿到的都是"全新"的数据。

def test_list_todos():
    """GET /todos：返回 200，响应体是列表，且含启动时初始化的数据。"""
    with TestClient(app) as client:
        response = client.get("/todos")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert data[0]["title"] == "学习 FastAPI 基础"


def test_get_one_todo():
    """GET /todos/1：返回 200，响应体 id 为 1。"""
    with TestClient(app) as client:
        response = client.get("/todos/1")
    assert response.status_code == 200
    assert response.json()["id"] == 1


def test_get_todo_not_found():
    """GET /todos/99999：不存在的 id 返回 404，且带中文 detail 提示。"""
    with TestClient(app) as client:
        response = client.get("/todos/99999")
    assert response.status_code == 404
    assert response.json()["detail"] == "待办 99999 不存在"


def test_create_todo():
    """POST /todos：201 + 服务端生成的 id + 回显请求内容。"""
    with TestClient(app) as client:
        response = client.post("/todos", json={"title": "写单元测试", "done": False})
    assert response.status_code == 201
    data = response.json()
    assert data["id"] == 3  # 初始数据到 id=2，新建的自然从 3 开始
    assert data["title"] == "写单元测试"
    assert data["done"] is False


def test_create_todo_missing_title():
    """POST /todos 缺少必填字段 title：返回 422 参数校验失败。"""
    with TestClient(app) as client:
        response = client.post("/todos", json={"done": True})
    assert response.status_code == 422
    errors = response.json()["detail"]
    assert any("title" in e.get("loc", []) for e in errors)


def test_dependency_override():
    """依赖替换：用假数据替换 get_todo_store，GET/POST 都只作用于假数据。"""
    fake_store = [{"id": 100, "title": "假数据待办", "done": True}]
    app.dependency_overrides[get_todo_store] = lambda: fake_store
    try:
        with TestClient(app) as client:
            listed = client.get("/todos")
            created = client.post("/todos", json={"title": "新假数据"})
        assert listed.status_code == 200
        assert listed.json() == fake_store        # GET 只看到假数据
        assert created.status_code == 201
        assert created.json()["id"] == 101        # id 从假数据的下一个开始
        assert len(fake_store) == 2               # 新建也写进了假数据
    finally:
        # 无论断言成败都清理，避免影响其它测试
        app.dependency_overrides.clear()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8012)


# ============ 练习题 ============
# 练习 1：再补一个 POST 的 422 测试：请求体带 title 但是空字符串，
#       即 client.post("/todos", json={"title": ""})，断言返回 422。
#       注意：这次触发的是 Pydantic 的 min_length=1 校验，
#       和"字段缺失"是两种不同原因的 422。
# 提示：仿照 test_create_todo_missing_title，函数名可叫 test_create_todo_empty_title。
#
# 练习 2：为 DELETE 接口写测试：删除存在的待办返回 200 和被删数据，
#       删除不存在的返回 404。
# 提示：client.delete("/todos/1") 与 client.delete("/todos/99999")，
#       分别断言状态码和响应内容。
#
# 练习 3：用 dependency_overrides 把依赖替换成空列表 []，
#       然后在一个 with 块里完成"POST 创建 → GET 列表"，
#       断言新建的 id 为 1 且列表里只有这一条。
#       这证明依赖替换对"读"和"写"都生效。
# 提示：app.dependency_overrides[get_todo_store] = lambda: []，
#       记得用 try/finally 在最后 clear()。
#
# 练习 4（综合）：写一个"完整生命周期"测试：POST 创建一条待办 →
#       GET 查它（200）→ DELETE 删它（200）→ 再 GET 它（404），
#       四步在同一个 with TestClient(app) 块里完成。
# 提示：用 created.json()["id"] 拿到新 id，再用 f-string 拼路径，
#       综合运用 GET / POST / DELETE / 404 与本文件所有知识点。
