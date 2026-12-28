
import base64
import hashlib
import http.server
import json
import hmac
import os
import random
import subprocess
import socket
import urllib.parse

HOST = "0.0.0.0"   
PORT = 8000


SECRET = os.environ.get("DEMO_SECRET", "demo123")

# ---------- 在这里写你的「输入 -> 返回」规则 ----------

def run(cmd):
    try:
        out = subprocess.check_output(cmd, shell=True, text=True, timeout=5)
        return out.strip()
    except Exception as e:
        return f"(执行失败: {e})"

def who():
    return (f"我是 Linux 主机：{socket.gethostname()}\n"
            f"系统：{run('uname -a')}")

def status():
    return (f"【CPU】\n{run('top -bn1 | head -5')}\n\n"
            f"【内存】\n{run('free -h')}\n\n"
            f"【磁盘】\n{run('df -h /')}")

def ip_addr():
    return (f"局域网 IP：{run('hostname -I')}\n\n"
            f"接口详情：\n{run('ip -br addr')}")

HELP = (
    "可用命令：\n"
    "  时间 / time         Linux 当前时间\n"
    "  你是谁 / who        主机名与系统\n"
    "  状态 / status       CPU / 内存 / 磁盘\n"
    "  负载 / uptime       运行时长与负载\n"
    "  进程 / ps           内存占用 Top 进程\n"
    "  端口 / port         正在监听的端口\n"
    "  IP / ip            局域网 IP 与接口\n"
    "  掷骰子 / dice        随机 1~6\n"
    "  哈希:xxx            计算 SHA256\n"
    "  编码:xxx            base64 编码\n"
    "  解码:xxx            base64 解码\n"
    "  大写:xxx / 小写:xxx  转换大小写\n"
    "  反转:xxx            反转文本\n"
    "  帮助 / help         显示本列表"
)

def respond(text):
    t = text.strip()
    if not t:
        return "请输入命令，或点击下面的按钮。输入「帮助」查看全部。"

    low = t.lower()

    # ---- 无参数命令 ----
    if low in ("时间", "time", "date"):
        return run("date '+%Y-%m-%d %H:%M:%S %Z'")
    if low in ("你是谁", "who", "身份"):
        return who()
    if low in ("状态", "status", "sys"):
        return status()
    if low in ("负载", "uptime"):
        return run("uptime")
    if low in ("进程", "ps"):
        return run("ps aux --sort=-%mem | head -10")
    if low in ("端口", "port"):
        return run("ss -tlnp 2>/dev/null | head -20")
    if low in ("ip", "地址"):
        return ip_addr()
    if low in ("掷骰子", "dice"):
        return f"🎲 掷出：{random.randint(1, 6)}"
    if low in ("帮助", "help", "?"):
        return HELP

    # ---- 带参数命令：格式「命令:内容」 ----
    if ":" in t:
        cmd, _, arg = t.partition(":")
        cmd, arg = cmd.strip().lower(), arg.strip()
        if not arg:
            return f"请在「{cmd}:」后面输入内容，例如：哈希:hello"
        if cmd in ("哈希", "hash", "sha"):
            return f"SHA256({arg}) = {hashlib.sha256(arg.encode()).hexdigest()}"
        if cmd in ("编码", "b64", "base64"):
            return f"base64({arg}) = {base64.b64encode(arg.encode()).decode()}"
        if cmd in ("解码", "unb64", "unbase64"):
            try:
                return f"解码结果 = {base64.b64decode(arg).decode()}"
            except Exception:
                return "解码失败：不是有效的 base64"
        if cmd in ("大写", "upper"):
            return arg.upper()
        if cmd in ("小写", "lower"):
            return arg.lower()
        if cmd in ("反转", "reverse", "rev"):
            return arg[::-1]

    # 默认：回显 + 反转，让观众看到确实经过了处理
    return f"收到「{t}」，长度 {len(t)} 字符；反转后是「{t[::-1]}」"

# ---------- HTTP 服务（一般不用改） ----------

def send_json(self, code, obj):
    body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    self.send_response(code)
    self.send_header("Content-Type", "application/json; charset=utf-8")
    self.send_header("Content-Length", str(len(body)))
    self.end_headers()
    self.wfile.write(body)

class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        # 页面本身不敏感，直接给；真正要密码的是 /ask
        if self.path in ("/", "/index.html"):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(PAGE.encode("utf-8"))
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path != "/ask":
            self.send_error(404)
            return

        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length)
        data = urllib.parse.parse_qs(raw.decode("utf-8"))

        # 优先从请求头 X-Auth 取密码，也允许表单字段 key（方便 curl）
        token = self.headers.get("X-Auth", "")
        if not token:
            token = data.get("key", [""])[0]

        if not hmac.compare_digest(token, SECRET):
            send_json(self, 401, {"reply": "密码错误或未提供"})
            return

        text = data.get("text", [""])[0]
        reply = respond(text)
        send_json(self, 200, {"reply": reply})

    def log_message(self, fmt, *args):
        print("[访问]", self.client_address[0], fmt % args)

PAGE = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Linux 消息站</title>
<style>
  :root {
    --bg1: #0b1120; --bg2: #111a30;
    --card: rgba(255,255,255,.05);
    --line: rgba(255,255,255,.10);
    --txt: #e8edf6; --sub: #93a0bb;
    --accent: #4da3ff; --green: #34d399; --cyan: #7dd3fc;
  }
  * { margin:0; padding:0; box-sizing:border-box; }
  body {
    min-height:100vh; display:flex; align-items:center; justify-content:center;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
    background:
      radial-gradient(900px 500px at 15% 10%, rgba(59,130,246,.22), transparent 60%),
      radial-gradient(800px 500px at 90% 90%, rgba(16,185,129,.14), transparent 60%),
      linear-gradient(160deg, var(--bg2), var(--bg1));
    color: var(--txt); padding:24px;
  }
  .card {
    width:100%; max-width:600px;
    background: var(--card);
    border:1px solid var(--line);
    border-radius:22px; padding:30px 28px;
    box-shadow: 0 40px 80px rgba(0,0,0,.5);
    backdrop-filter: blur(14px);
    animation: rise .5s ease;
  }
  @keyframes rise { from { opacity:0; transform:translateY(14px);} to { opacity:1; transform:none;} }
  .head { display:flex; align-items:center; gap:12px; margin-bottom:4px; }
  .logo { width:38px; height:38px; border-radius:11px; display:flex; align-items:center; justify-content:center;
          background:linear-gradient(135deg,#3b82f6,#2563eb); font-size:20px; box-shadow:0 6px 18px rgba(59,130,246,.4); }
  .titles h1 { font-size:20px; font-weight:650; letter-spacing:.3px; }
  .titles .status { font-size:12px; color:var(--sub); display:flex; align-items:center; gap:6px; margin-top:2px; }
  .dot { width:8px; height:8px; border-radius:50%; background:var(--green); box-shadow:0 0 10px var(--green); animation:pulse 2s infinite; }
  @keyframes pulse { 50% { opacity:.5; } }
  .sub { color:var(--sub); font-size:13px; margin:6px 0 22px; }

  .field { margin-bottom:14px; }
  label { display:block; font-size:12px; color:var(--sub); margin:0 0 6px 2px; letter-spacing:.3px; }
  .input-wrap { display:flex; gap:10px; align-items:stretch; }
  input[type=password], input[type=text] {
    width:100%; padding:12px 14px; border-radius:11px;
    border:1px solid var(--line); background:rgba(6,10,20,.55); color:var(--txt);
    font-size:14px; outline:none; transition:.15s;
  }
  input:focus { border-color:var(--accent); box-shadow:0 0 0 3px rgba(77,163,255,.16); }
  button.primary {
    padding:12px 24px; border:none; border-radius:11px; cursor:pointer;
    background:linear-gradient(135deg,#3b82f6,#2563eb); color:#fff;
    font-size:14px; font-weight:600; letter-spacing:.4px; transition:.15s; white-space:nowrap;
    box-shadow:0 8px 20px rgba(37,99,235,.35);
  }
  button.primary:hover { filter:brightness(1.12); transform:translateY(-1px); }
  button.primary:active { transform:translateY(1px); }

  .chips { display:flex; flex-wrap:wrap; gap:8px; margin:4px 0 18px; }
  .chip {
    padding:8px 14px; border-radius:999px; font-size:13px; cursor:pointer; user-select:none;
    background:rgba(255,255,255,.06); border:1px solid var(--line); color:#c9d4e8; transition:.15s;
  }
  .chip:hover { background:rgba(77,163,255,.20); border-color:var(--accent); color:#fff; transform:translateY(-1px); }
  .chip:active { transform:translateY(1px); }
  .chip.arg { border-style:dashed; color:var(--sub); }
  .chip.arg:hover { color:#fff; }

  .out-head { display:flex; align-items:center; gap:8px; font-size:12px; color:var(--sub);
              letter-spacing:.5px; margin:0 0 8px 2px; text-transform:uppercase; }
  .out-head::before { content:""; width:6px; height:6px; border-radius:50%; background:var(--cyan); }
  #r {
    padding:16px; border-radius:13px;
    background:rgba(2,5,11,.6); border:1px solid var(--line);
    font-family: "SF Mono", "Cascadia Code", Consolas, "Courier New", monospace;
    font-size:13px; line-height:1.7; white-space:pre-wrap; word-break:break-word;
    min-height:64px; color:var(--cyan);
  }
  #r.err { color:#fca5a5; border-color:rgba(252,165,165,.35); }
</style>
</head>
<body>
  <div class="card">
    <div class="head">
      <div class="logo">🐧</div>
      <div class="titles">
        <h1>Linux 消息站</h1>
        <div class="status"><span class="dot"></span>服务在线 · Windows ⇄ Linux</div>
      </div>
    </div>
    <p class="sub">从 Windows 发一条指令，看 Linux 实时返回结果</p>

    <div class="field">
      <label for="p">🔑 访问密码</label>
      <input id="p" type="password" placeholder="输入密码（首次验证后记住）" autocomplete="off">
    </div>

    <div class="field">
      <label for="t">⌨️ 指令</label>
      <div class="input-wrap">
        <input id="t" type="text" placeholder="输入指令，或点下面的按钮" autocomplete="off"
               onkeydown="if(event.key==='Enter')go()">
        <button class="primary" onclick="go()">发送</button>
      </div>
    </div>

    <div class="chips">
      <span class="chip" onclick="send('时间')">🕐 时间</span>
      <span class="chip" onclick="send('你是谁')">💻 你是谁</span>
      <span class="chip" onclick="send('状态')">📊 状态</span>
      <span class="chip" onclick="send('负载')">📈 负载</span>
      <span class="chip" onclick="send('进程')">⚙️ 进程</span>
      <span class="chip" onclick="send('端口')">🔌 端口</span>
      <span class="chip" onclick="send('IP')">🌐 IP</span>
      <span class="chip" onclick="send('掷骰子')">🎲 掷骰子</span>
      <span class="chip" onclick="send('帮助')">❓ 帮助</span>
      <span class="chip arg" onclick="fill('哈希:')"># 哈希</span>
      <span class="chip arg" onclick="fill('编码:')">🔤 编码</span>
      <span class="chip arg" onclick="fill('反转:')">🔁 反转</span>
      <span class="chip arg" onclick="fill('大写:')">🔠 大写</span>
      <span class="chip arg" onclick="fill('小写:')">🔡 小写</span>
    </div>

    <div class="out-head">输出</div>
    <div id="r">等待输入…</div>
  </div>

<script>
let token = localStorage.getItem('token') || '';

async function ask(text){
  const p = document.getElementById('p');
  if(p.value){ token = p.value; localStorage.setItem('token', token); }
  const r = document.getElementById('r');
  if(!text || !text.trim()){ r.textContent = '请输入点什么…'; r.classList.add('err'); return; }
  const res = await fetch('/ask', {
    method:'POST',
    headers:{'Content-Type':'application/x-www-form-urlencoded','X-Auth': token},
    body:'text=' + encodeURIComponent(text)
  });
  const j = await res.json();
  if(res.status === 401){
    r.textContent = '密码错误或未输入密码';
    r.classList.add('err');
  } else {
    r.textContent = j.reply;
    r.classList.remove('err');
  }
}

function go(){ ask(document.getElementById('t').value); }

function send(s){
  document.getElementById('t').value = s;
  ask(s);
}

function fill(s){
  const t = document.getElementById('t');
  t.value = s;
  t.focus();
}
</script>
</body>
</html>"""

if __name__ == "__main__":
    server = http.server.ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"运行中：http://{HOST}:{PORT}")
    print(f"访问密码：{SECRET}")
    print(f"Windows 用浏览器访问 http://<Linux的IP>:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
