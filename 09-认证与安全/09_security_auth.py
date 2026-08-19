"""
第 9 章：认证与安全
===================

本文件演示 FastAPI 的认证与安全基础知识：
1. HTTPBasic 简单认证（fastapi.security.HTTPBasic）
2. OAuth2 密码流 + JWT（OAuth2PasswordBearer / OAuth2PasswordRequestForm / python-jose）
3. 用 bcrypt 安全地存储与校验密码（绝不存明文）
4. 用依赖注入保护端点，返回当前登录用户信息
5. 认证（你是谁）与授权（你能做什么）的区别演示

运行方式：
    python 09_security_auth.py
或（开发时热重载）：
    uvicorn 09_security_auth:app --reload

演示账号（硬编码示例用户，本课程阶段不接数据库）：
    username: alice   密码: alice123
    username: admin   密码: admin123
"""

import os
from datetime import datetime, timedelta, timezone

import bcrypt
from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.security import (
    HTTPBasic,
    HTTPBasicCredentials,
    OAuth2PasswordBearer,
    OAuth2PasswordRequestForm,
)
from jose import JWTError, jwt
from pydantic import BaseModel

app = FastAPI(title="第 9 章：认证与安全", version="1.0.0")

# ============ 配置 ============
# SECRET_KEY：绝不能硬编码在代码里！生产环境必须通过环境变量注入（见 9.9 安全注意点）。
# 下面的默认值只用于本地演示，一旦部署到公网，必须换成你自己的随机密钥！
SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-demo-key-please-change-in-production")
ALGORITHM = "HS256"                       # JWT 签名算法
ACCESS_TOKEN_EXPIRE_MINUTES = 30          # token 默认有效期：30 分钟


# ============ Pydantic 模型 ============
class Token(BaseModel):
    """登录接口的返回体：token 字符串 + 类型。"""
    access_token: str
    token_type: str


class User(BaseModel):
    """对外暴露的用户信息（绝不包含 hashed_password）。"""
    username: str
    full_name: str | None = None
    email: str | None = None
    disabled: bool | None = None


class UserInDB(User):
    """"数据库里的用户"：比 User 多一个密码哈希字段，只能内部使用。"""
    hashed_password: str


# ============ 硬编码示例用户 ============
# 注意：字典里存的不是明文密码，而是 bcrypt 哈希！
# 哈希是怎么来的？用 bcrypt 库生成一次即可（每次结果不同，因为带随机盐）：
#     import bcrypt
#     bcrypt.hashpw("alice123".encode(), bcrypt.gensalt())
# 本文件直接给出生成好的哈希值（cost=12），运行时不重新生成：
ALICE_HASH = "$2b$12$/fcXvP64BURP1rgI1gR4RuZfU/Ixtn2q9h2d8MvSw6wsplncjcElu"  # 明文密码: alice123
ADMIN_HASH = "$2b$12$afS8abS71TLCPCgvnTEjXeufx/PlTXwkr6jALUGU5hzoCUIlALFA2"  # 明文密码: admin123

USERS = {
    "alice": {
        "username": "alice",
        "full_name": "Alice 小王",
        "email": "alice@example.com",
        "hashed_password": ALICE_HASH,
        "disabled": False,
    },
    "admin": {
        "username": "admin",
        "full_name": "系统管理员",
        "email": "admin@example.com",
        "hashed_password": ADMIN_HASH,
        "disabled": False,
    },
}


# ============ 工具函数 ============
def get_user(db: dict, username: str) -> UserInDB | None:
    """按用户名从"数据库"（这里就是硬编码字典）里取用户，找不到返回 None。"""
    if username in db:
        return UserInDB(**db[username])
    return None


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """用 bcrypt.checkpw 校验密码：把用户输入的明文和库里存的哈希比对。
    注意：我们永远不会"解密"哈希，也不该自己发明加密算法，交给 bcrypt 即可。"""
    try:
        return bcrypt.checkpw(plain_password.encode(), hashed_password.encode())
    except ValueError:
        # 库里存的哈希格式不合法时（如被改坏），安全起见一律视为密码错误
        return False


# ============ HTTPBasic 简单认证 ============
# HTTPBasic 原理：客户端把"用户名:密码"用 base64 编码后放在请求头
#   Authorization: Basic dXNlcjpwYXNz 里发过来；FastAPI 负责解码。
# basic_auth 作为依赖对象，会解析请求头并给出 HTTPBasicCredentials（含 username/password）。
basic_auth = HTTPBasic()


def verify_basic_auth(credentials: HTTPBasicCredentials = Depends(basic_auth)) -> UserInDB:
    """HTTPBasic 校验依赖：核对用户名存在且密码正确，否则直接抛 401。"""
    user = get_user(USERS, credentials.username)
    if user is None or not verify_password(credentials.password, user.hashed_password):
        # headers={"WWW-Authenticate": "Basic"} 是 HTTP 标准，告诉浏览器"弹个登录框"
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户名或密码错误",
            headers={"WWW-Authenticate": "Basic"},
        )
    return user


# ============ OAuth2 密码流 + JWT ============
# 一句话理解 OAuth2 密码流：客户端把用户名密码交给登录端点，换回一个 token，
# 之后每次请求只带 token（Authorization: Bearer <token>），不再反复传用户名密码。
#
# tokenUrl="token" 表示"换 token 的登录端点在 /token"——它既写进交互文档，
# 也告诉客户端该去哪里登录。
# oauth2_scheme 作为依赖使用时，会从请求头里取出 Bearer token；没带就自动抛 401。
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")


def create_access_token(data: dict, expires_delta: timedelta | None = None) -> str:
    """签发 JWT：把要携带的信息放进 payload，用 SECRET_KEY 签名，并带上过期时间 exp。
    exp 是 JWT 标准字段（过期时间戳），超过它后 token 自动失效。"""
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def get_current_user(token: str = Depends(oauth2_scheme)) -> UserInDB:
    """核心依赖：解析 token → 找到当前用户 → 返回给端点使用。
    任何"需要登录"的端点，只要声明 Depends(get_current_user) 就能拿到当前用户。"""
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="无法验证凭据",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str | None = payload.get("sub")  # sub（subject）是 JWT 约定字段，我们放用户名
        if username is None:
            raise credentials_exception
    except JWTError:
        # 签名不对 / token 过期 / 格式损坏，都算认证失败
        raise credentials_exception
    user = get_user(USERS, username)
    if user is None:
        raise credentials_exception
    return user


def get_current_active_user(current_user: UserInDB = Depends(get_current_user)) -> UserInDB:
    """在"已登录"的基础上再检查账号是否被禁用（这也算授权层面的一步）。"""
    if current_user.disabled:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="该账号已被禁用")
    return current_user


# ============ 演示端点 ============

@app.get("/")
def root():
    """根路径：欢迎页 + 各演示端点说明（全部公开）。"""
    return {
        "message": "第 9 章：认证与安全 演示服务",
        "公开端点": "GET /public —— 任何人都能访问",
        "HTTPBasic 认证": "GET /basic-auth —— 请求头带 Authorization: Basic base64(用户名:密码)",
        "OAuth2 登录（换 JWT）": "POST /token —— 表单提交 username / password，返回 access_token",
        "JWT 保护端点": [
            "GET /users/me —— 请求头带 Authorization: Bearer <token>，返回当前用户",
            "GET /admin —— 只有 admin 账号能访问（授权演示）",
        ],
        "提示": "打开交互文档 /docs，点右上角 Authorize 按钮即可测试认证",
    }


@app.get("/public")
def public_info():
    """公开端点：不需要任何认证，用来和受保护端点做对比。"""
    return {"message": "这是公开端点，任何人（包括匿名用户）都能访问。"}


@app.get("/basic-auth", summary="HTTPBasic 保护的端点")
def basic_auth_protected(current_user: UserInDB = Depends(verify_basic_auth)):
    """被 HTTPBasic 保护的端点：依赖注入帮我们完成校验，校验不过直接 401。"""
    return {
        "message": f"认证成功，欢迎 {current_user.full_name}！",
        "说明": "HTTPBasic 每次请求都要带用户名密码，适合内部小工具，不适合公网产品",
        "user": current_user.username,
    }


@app.post("/token", response_model=Token, summary="OAuth2 登录：用用户名密码换 JWT")
def login(form_data: OAuth2PasswordRequestForm = Depends()):
    """登录端点：接收表单里的 username / password，校验通过就签发 JWT。
    OAuth2PasswordRequestForm 已替我们解析了表单字段，还兼容 /docs 的 Authorize 交互。"""
    user = get_user(USERS, form_data.username)
    if user is None or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户名或密码错误",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token = create_access_token(data={"sub": user.username})
    return Token(access_token=access_token, token_type="bearer")


@app.get("/users/me", response_model=User, summary="JWT 保护的端点：返回当前用户")
def read_users_me(current_user: UserInDB = Depends(get_current_active_user)):
    """受保护端点：依赖注入自动完成"解析 token → 查用户"，端点里直接使用当前用户。
    response_model=User 会把 hashed_password 过滤掉，绝不外泄。"""
    return current_user


@app.get("/admin", response_model=User, summary="授权演示：仅 admin 可访问")
def read_admin_only(current_user: UserInDB = Depends(get_current_active_user)):
    """认证负责"你是谁"，授权负责"你能做什么"。
    认证通过（能拿到当前用户）之后，这里再检查角色：只有 admin 能访问，否则 403。"""
    if current_user.username != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="需要管理员权限")
    return current_user


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8009)


# ============ 练习题 ============
# 练习 1：为当前登录用户添加一个"我的待办"端点 GET /users/me/todos，
#         返回一个硬编码的待办列表（如 ["写讲义", "改代码"]）。
# 提示：复用 get_current_user 依赖拿到当前用户，端点里直接返回列表即可。
#
# 练习 2：给登录端点 POST /token 增加一个可选参数 expires_minutes（int | None = None），
#         调用方传了它就用它作为 token 有效期（分钟），没传就用默认的 30 分钟。
# 提示：额外表单参数用 from fastapi import Form（如 expires_minutes: int | None = Form(None)），
#       把 timedelta(minutes=expires_minutes) 传给 create_access_token。
#
# 练习 3：新增端点 GET /admin/status，只有 admin 账号能访问并返回 {"status": "ok"}，
#         其他账号一律 403。
# 提示：复用 get_current_active_user，在端点里判断 current_user.username 是否等于 "admin"。
#
# 练习 4（综合题）：实现"个人资料修改"端点 PUT /users/me：
#         - 请求体用 Pydantic 模型 UserUpdate（可选字段：full_name、email，均可不传）；
#         - 只有登录用户本人能修改（复用 get_current_active_user）；
#         - 修改后写回 USERS 字典，并返回更新后的用户（response_model=User）。
# 提示：定义 class UserUpdate(BaseModel)，字段默认 None；
#       用 model_dump(exclude_unset=True) 只取出真正传了的字段，再更新 USERS 里的对应条目。
