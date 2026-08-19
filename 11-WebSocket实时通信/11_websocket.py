"""
第 11 章：WebSocket 实时通信

本文件演示 WebSocket 在 FastAPI 中的用法，包含三个部分：
    1. GET /      —— 返回一个内嵌 HTML 测试页（含十几行原生 JavaScript 客户端）
    2. /ws/echo   —— 回显端点：客户端发什么，服务器带前缀原样返回什么
    3. /ws/chat   —— 简易聊天室：一个客户端发的消息，广播给所有在线连接

运行方式（任选其一）：
    1. 命令行（推荐，带自动重启）：
       uvicorn 11_websocket:app --reload --port 8011
    2. 直接运行本文件：
       python 11_websocket.py

启动后：
    1. 浏览器打开 http://127.0.0.1:8011 ，开两个标签页即可测试聊天室；
    2. http://127.0.0.1:8011/docs 能看到端点列表，但 WebSocket 端点
       无法像 HTTP 接口那样点 "Try it out"，交互测试请在测试页里进行。
"""

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse

# 创建 FastAPI 应用实例
app = FastAPI(title="第 11 章：WebSocket 实时通信")

# 全局在线连接列表：每个连上来的客户端，都会有一个 WebSocket 对象被加进来。
# 注意：这是内存变量，服务器重启后就会清空（生产环境会用 Redis 等存储）。
connections: list[WebSocket] = []


async def broadcast(message: str) -> None:
    """把一条消息群发给所有在线连接。"""
    # 用 list(connections) 复制一份再遍历：遍历过程中如果有连接被移除，
    # 不会触发"边遍历边修改列表"的报错或漏元素问题。
    for conn in list(connections):
        try:
            await conn.send_text(message)
        except Exception:
            # 发送失败，说明这个连接已经断开（可能刚断、还没从列表移除），
            # 把它清掉，避免下次再发给它；移除前先判断，防止重复移除报错。
            if conn in connections:
                connections.remove(conn)


# 测试页的 HTML 字符串：普通 GET 端点把它原样返回给浏览器。
# 页面里内嵌了一个用原生 JavaScript 写的最小 WebSocket 客户端，
# 支持"回显"和"聊天室"两种模式，开两个标签页就能演示实时聊天。
HTML_PAGE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <title>WebSocket 测试页（端口 8011）</title>
</head>
<body>
  <h2>WebSocket 测试页</h2>
  <p>
    模式：
    <select id="mode">
      <option value="echo">回显（/ws/echo）</option>
      <option value="chat" selected>聊天室（/ws/chat）</option>
    </select>
    <button onclick="connect()">连接</button>
    <button onclick="disconnect()">断开</button>
  </p>
  <p>
    <input id="msg" placeholder="输入消息，回车发送" size="40">
    <button onclick="send()">发送</button>
  </p>
  <div id="log" style="white-space: pre-wrap; border: 1px solid #ccc;
       padding: 8px; height: 300px; overflow-y: auto;"></div>

  <script>
    let ws = null;
    const log = document.getElementById("log");
    const show = (s) => { log.textContent += s + "\\n"; log.scrollTop = log.scrollHeight; };

    function connect() {
      const mode = document.getElementById("mode").value;
      // location.host 就是当前页面地址（127.0.0.1:8011），ws:// 表示 WebSocket 协议
      ws = new WebSocket("ws://" + location.host + "/" + (mode === "echo" ? "ws/echo" : "ws/chat"));
      ws.onopen = () => show("已连接：" + ws.url);
      ws.onmessage = (e) => show("收到：" + e.data);
      ws.onclose = () => show("连接已断开");
    }

    function disconnect() { if (ws) ws.close(); }

    function send() {
      const input = document.getElementById("msg");
      if (ws && ws.readyState === WebSocket.OPEN) ws.send(input.value);
      input.value = "";
    }

    // 在输入框里按回车也触发发送
    document.getElementById("msg").addEventListener("keydown", (e) => {
      if (e.key === "Enter") send();
    });
  </script>
</body>
</html>
"""


# ============ 演示端点 1：内嵌 HTML 测试页 ============
# 一个普通的 GET 端点，返回 HTML 字符串。浏览器打开 http://127.0.0.1:8011
# 就能看到测试页，不用装任何前端工具。
@app.get("/")
async def index() -> HTMLResponse:
    return HTMLResponse(HTML_PAGE)


# ============ 演示端点 2：回显 ============
# @app.websocket 声明这是一个 WebSocket 端点；函数必须是 async def，
# 参数 websocket 是当前这条连接的 WebSocket 对象。
# 注意：每个客户端连上来，这个函数都会独立运行一份。
@app.websocket("/ws/echo")
async def websocket_echo(websocket: WebSocket):
    # 第一步：接受连接（握手之后的正式确认），之后才能收发消息
    await websocket.accept()
    while True:
        try:
            # receive_text() 会一直等待，直到收到客户端发来的下一条文本消息
            text = await websocket.receive_text()
            # 收到后加个前缀，原样返回给这一个客户端
            await websocket.send_text(f"回显：{text}")
        except WebSocketDisconnect:
            # 客户端断开（关页面、刷新、断网）时会抛这个异常，跳出循环即可
            break


# ============ 演示端点 3：简易聊天室（连接管理 + 广播） ============
@app.websocket("/ws/chat")
async def websocket_chat(websocket: WebSocket):
    await websocket.accept()
    # 1. 连接建立：把当前连接加进全局列表，之后广播才能找到它
    connections.append(websocket)
    try:
        # 2. 收消息循环：每收到一条，就广播给所有在线连接
        while True:
            text = await websocket.receive_text()
            await broadcast(text)
    except WebSocketDisconnect:
        # 3. 客户端断开时会抛 WebSocketDisconnect，这里可以什么都不做
        pass
    finally:
        # 4. 无论以什么方式退出，都要把连接从列表里移除，
        #    否则"僵尸连接"会一直留在列表里、广播时还发不出去。
        if websocket in connections:
            connections.remove(websocket)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8011)


# ============ 练习题 ============
# 练习 1（易）：给回显端点 /ws/echo 加一个"消息计数器"：回显时带上编号，
#        例如第 1 次发"你好"，回显为"第 1 条：你好"。
# 提示：计数器 count 要放在 while 循环外初始化；循环内先 count += 1，
#       再把编号拼进回显文本。
#
# 练习 2（中）：给聊天室加"在线人数"广播：有新连接建立时，向所有人广播
#        "新朋友加入，当前在线 N 人"；有人断开时广播"有人离开，当前在线 N 人"。
# 提示：用 len(connections) 取人数；加入消息放在 append 之后、循环之前；
#       离开消息放在 finally 里，并且要先 remove 再广播，人数才是准确的。
#
# 练习 3（中）：让聊天室"不回声"：消息只发给除发送者以外的其他连接，
#        即发送者自己看不到自己发的话（群聊时消息更自然）。
# 提示：给 broadcast 增加第二个参数 exclude: WebSocket | None = None，
#       遍历时用 if conn is exclude: continue 跳过它；
#       聊天室端点改成调用 broadcast(text, exclude=websocket)。
#
# 练习 4（综合）：给聊天室加"客户端昵称"：把首条消息当作昵称，
#       之后收到的每条消息都广播成"【昵称】消息内容"；
#       加分项：有人加入/离开时广播"【昵称】加入了聊天室 / 离开了聊天室"。
# 提示：在 while 循环之前先 receive_text() 一次，作为昵称保存；
#       循环里广播时用 f"【{nickname}】{text}" 拼上昵称前缀；
#       加入/离开广播放在 accept 之后与 finally 里（参考练习 2 的位置）。
# =========================================
