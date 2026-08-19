"""第 6 章：数据库与 SQLAlchemy

本文件演示：
- 用 SQLAlchemy 2.0 语法定义 ORM 模型（Base / Mapped / mapped_column）
- 连接 SQLite 文件数据库（sqlite:///./shop.db），首次启动自动建表
- 用 SessionLocal + get_db（yield 依赖）管理数据库会话
- 用 Pydantic schema（model_config = ConfigDict(from_attributes=True)）
  完成 ORM 对象与 JSON 的转换，实现完整的 CRUD 接口

运行方式：
    python 06_database.py
    或
    uvicorn 06_database:app --reload
然后打开 http://127.0.0.1:8006/docs 查看交互式文档。

说明：shop.db 会自动生成在当前目录；想重置数据，删掉 shop.db 再重启即可。
"""
from datetime import datetime, timezone
from typing import Generator

from fastapi import Depends, FastAPI, HTTPException, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import DateTime, String, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

app = FastAPI(title="第 6 章：数据库与 SQLAlchemy")


# ============ 1. 创建引擎：连接 SQLite 文件数据库 ============
# "sqlite:///./shop.db" 表示当前目录下的 shop.db 文件，首次访问会自动创建文件。
# check_same_thread=False：FastAPI 会用线程池执行同步端点，
# 而 SQLite 默认禁止连接跨线程使用，关掉这个检查才能正常并发。
engine = create_engine(
    "sqlite:///./shop.db",
    connect_args={"check_same_thread": False},
    echo=False,  # 改为 True 可在终端打印 SQL 语句，方便学习调试
)


# ============ 2. 定义模型：一个 Python 类 = 一张数据库表 ============
class Base(DeclarativeBase):
    """所有 ORM 模型的基类（SQLAlchemy 2.0 声明式写法）"""
    pass


class Item(Base):
    """商品表"""

    __tablename__ = "items"

    id: Mapped[int] = mapped_column(primary_key=True)       # 主键，自增
    name: Mapped[str] = mapped_column(String(50))           # 商品名，最长 50 字符
    price: Mapped[float]                                    # 价格（浮点数）
    is_offer: Mapped[bool] = mapped_column(default=False)   # 是否促销，默认 False
    created_at: Mapped[datetime] = mapped_column(           # 创建时间，默认当前 UTC 时间
        DateTime, default=lambda: datetime.now(timezone.utc)
    )


# ============ 3. 建表：启动时自动创建（幂等，不会重复建、不会动已有表） ============
Base.metadata.create_all(bind=engine)


# ============ 4. 会话工厂与 get_db 依赖 ============
# sessionmaker 是一个"会话工厂"：每次调用 SessionLocal() 返回一个新的数据库会话。
SessionLocal = sessionmaker(bind=engine)


def get_db() -> Generator[Session, None, None]:
    """FastAPI 依赖：每个请求创建自己的会话，请求结束自动关闭"""
    db = SessionLocal()
    try:
        yield db          # 把会话交给端点使用（第 5 章学过的 yield 依赖）
    finally:
        db.close()        # 无论端点成功还是抛异常，请求结束后都会关闭会话


# ============ 5. Pydantic 接口模型（输入 / 输出分离） ============
class ItemCreate(BaseModel):
    """创建商品时前端提交的数据"""
    name: str
    price: float
    is_offer: bool = False


class ItemUpdate(BaseModel):
    """更新商品时前端提交的数据（全部可选，只更新传了的字段）"""
    name: str | None = None
    price: float | None = None
    is_offer: bool | None = None


class ItemOut(BaseModel):
    """返回给前端的商品数据"""
    model_config = ConfigDict(from_attributes=True)  # 允许从 ORM 对象自动读取属性

    id: int
    name: str
    price: float
    is_offer: bool
    created_at: datetime


# ============ 6. 演示端点：完整 CRUD ============

# ---- 6.1 创建商品：POST /items ----
@app.post("/items", response_model=ItemOut, status_code=201)
def create_item(item: ItemCreate, db: Session = Depends(get_db)):
    """接收 JSON 请求体，写入数据库，返回带 id 和 created_at 的完整记录"""
    db_item = Item(**item.model_dump())   # Pydantic 对象 -> 字典 -> ORM 对象
    db.add(db_item)       # 第一步：加入会话（此时还没写进数据库）
    db.commit()           # 第二步：提交事务，真正写入数据库
    db.refresh(db_item)   # 第三步：从数据库重新读，拿到自增的 id 和默认的 created_at
    return db_item


# ---- 6.2 商品列表（分页）：GET /items?limit=10&offset=0 ----
@app.get("/items", response_model=list[ItemOut])
def list_items(
    limit: int = Query(10, ge=1, le=100),   # 每页最多返回多少条
    offset: int = Query(0, ge=0),           # 跳过前 offset 条
    db: Session = Depends(get_db),
):
    """offset 用于"翻页"：第 1 页 offset=0，第 2 页 offset=10（每页 10 条）"""
    stmt = select(Item).order_by(Item.id).offset(offset).limit(limit)
    # scalars() 取出查询结果的第一列（也就是 Item 对象），.all() 转成列表
    return db.execute(stmt).scalars().all()


# ---- 6.3 查询单个商品：GET /items/{item_id} ----
@app.get("/items/{item_id}", response_model=ItemOut)
def get_item(item_id: int, db: Session = Depends(get_db)):
    """按主键查询，找不到返回 404（第 7 章会系统讲错误处理，这里先用到最基础的）"""
    item = db.get(Item, item_id)   # Session.get：按主键快速查询
    if item is None:
        raise HTTPException(status_code=404, detail="商品不存在")
    return item


# ---- 6.4 更新商品：PUT /items/{item_id} ----
@app.put("/items/{item_id}", response_model=ItemOut)
def update_item(item_id: int, payload: ItemUpdate, db: Session = Depends(get_db)):
    """只更新前端提交的字段，其余字段保持不变"""
    item = db.get(Item, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="商品不存在")
    # exclude_unset=True：只取前端真正传了的字段，避免把没传的字段覆盖成 None
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(item, field, value)   # 把新值逐个赋给 ORM 对象的属性
    db.commit()
    db.refresh(item)
    return item


# ---- 6.5 删除商品：DELETE /items/{item_id} ----
@app.delete("/items/{item_id}", status_code=204)
def delete_item(item_id: int, db: Session = Depends(get_db)):
    """删除成功返回 204（无内容），找不到返回 404"""
    item = db.get(Item, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="商品不存在")
    db.delete(item)
    db.commit()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8006)


# ============ 练习题（共 5 道，由易到难，先自己动手做再看讲义参考答案） ============
#
# 练习 1（入门）：给 GET /items 增加两个可选查询参数 min_price、max_price，
#     只返回价格在 [min_price, max_price] 区间内的商品。
#     提示：参数类型写成 float | None = Query(default=None, ge=0)；
#           筛选用 select(Item).where(Item.price >= min_price)，
#           where 里多个条件用逗号分隔即可。
#
# 练习 2（入门）：给 Item 表增加 category 分类字段（字符串，默认 "未分类"），
#     并同步修改 ItemCreate 和 ItemOut，让创建和返回都带上分类。
#     提示：模型加 category: Mapped[str] = mapped_column(String(30), default="未分类")；
#           注意 create_all 不会给已存在的表加列，要删掉 shop.db 再重启重建。
#
# 练习 3（进阶）：写一个按名称精确查找的端点 GET /items/by-name/{name}，
#     找到返回该商品，找不到返回 404。
#     提示：select(Item).where(Item.name == name) + scalar_one_or_none()；
#           必须把它定义在 GET /items/{item_id} 之前，否则 /items/by-name/xxx
#           会被 {item_id} 先匹配而报 422（by-name 无法转成整数）。
#
# 练习 4（进阶）：写一个统计端点 GET /items/stats，返回
#     {"count": 商品总数, "avg_price": 平均价格}。
#     提示：from sqlalchemy import func；
#           select(func.count(Item.id), func.avg(Item.price))，
#           db.execute(stmt).one() 取出结果；同样记得放在 /items/{item_id} 之前；
#           空表时 avg 返回 None，可以用 or 0.0 兜底。
#
# 练习 5（综合题）：给 Item 增加库存字段 quantity（默认 0），并实现购买流程：
#     POST /items/{item_id}/buy —— 商品不存在返回 404；库存不足返回 400；
#     购买成功则库存减 1，返回更新后的商品。
#     提示：综合运用模型字段、schema、按主键查询、提交事务、HTTPException；
#           先 db.get(Item, item_id) 判空，再判断 quantity <= 0 返回 400，
#           最后 quantity -= 1、commit、refresh 并返回。
