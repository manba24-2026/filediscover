#!/usr/bin/env python3
# server.py —— 放到「目标」Linux 机器上运行，浏览器里得到一个真实远程 shell
# 依赖：仅 Python 标准库（python3 自带）
#
# ⚠️ 安全说明：这是一个带共享密码鉴权的「真实 shell」，输入什么命令就在 Linux 上执行什么。
#    只用于你自己控制的机器 / 沙箱 / 演示。务必：
#      1) 修改 DEMO_SECRET 密码
#      2) 只在局域网 / 本机使用，绝不暴露到公网（否则等于把 shell 交给别人）
#      3) 更安全：改用 SSH 隧道访问（ssh -L 8000:127.0.0.1:8000 用户@IP -N）
import http.server
import json
import hmac
import os
import socket
import subprocess
import threading
import urllib.parse

# 默认只监听本机 127.0.0.1，配合 SSH 隧道使用（端口不对外暴露）。
# 如果确实要在局域网直接访问，运行前设：HOST='0.0.0.0'（慎用，等于把 shell 暴露给局域网）
HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "8000"))

# 访问密码：从环境变量 DEMO_SECRET 读取
SECRET = os.environ.get("DEMO_SECRET", "demo123")

# 自动关闭：设为秒数后，程序到时间自动退出（0 = 不自动关闭）
# 例：AUTO_CLOSE=60 python3 server.py  → 60 秒后自动停止
AUTO_CLOSE = int(os.environ.get("AUTO_CLOSE", "60"))

# 当前工作目录：cd 状态由服务端保存（每条命令都在新子进程里跑，所以不能靠子进程记住）
HOME = os.path.expanduser("~")
CWD = HOME
OLDPWD = HOME

# ---------- shell 执行 ----------

def run(cmd):
    """在 CWD 下执行任意 shell 命令，合并 stdout/stderr 返回。"""
    try:
        p = subprocess.run(
            cmd, shell=True, text=True, capture_output=True, timeout=30, cwd=CWD
        )
        out = (p.stdout or "") + (p.stderr or "")
        if out.strip():
            return out.rstrip()
        return f"(exit {p.returncode})"
    except subprocess.TimeoutExpired:
        return "(命令超时：已中断)"
    except Exception as e:
        return f"(执行失败: {e})"

def handle_cd(arg):
    """在服务端持久化当前目录。"""
    global CWD, OLDPWD
    arg = arg.strip().strip('"').strip("'")
    if not arg:
        target = HOME
    elif arg == "-":
        target = OLDPWD
    else:
        raw = os.path.expanduser(arg)
        target = raw if os.path.isabs(raw) else os.path.join(CWD, raw)
    target = os.path.realpath(target)
    if os.path.isdir(target):
        OLDPWD, CWD = CWD, target
        return ""
    return f"bash: cd: {arg}: No such file or directory"

def display_cwd():
    return "~" if CWD == HOME else CWD

def respond(text):
    t = text.strip()
    if not t:
        return "(空命令)"
    # cd 需要持久化目录，单独处理；其余命令直接交给 Linux shell
    if t == "cd" or t.startswith("cd "):
        return handle_cd(t[2:].strip())
    return run(t)

def target_info():
    return {
        "host": socket.gethostname(),
        "user": run("whoami") or "?",
        "kernel": run("uname -r"),
        "os": run("uname -o"),
        "ip": run("hostname -I 2>/dev/null") or "127.0.0.1",
        "uptime": run("uptime -p"),
        "cwd": display_cwd(),
    }

# ---------- HTTP 服务 ----------

def send_json(self, code, obj):
    body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    self.send_response(code)
    self.send_header("Content-Type", "application/json; charset=utf-8")
    self.send_header("Content-Length", str(len(body)))
    self.end_headers()
    self.wfile.write(body)

class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(PAGE.encode("utf-8"))
        elif self.path == "/info":
            send_json(self, 200, target_info())
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path != "/ask":
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length)
        data = urllib.parse.parse_qs(raw.decode("utf-8"))

        token = self.headers.get("X-Auth", "")
        if not token:
            token = data.get("key", [""])[0]
        if not hmac.compare_digest(token, SECRET):
            send_json(self, 401, {"reply": "密码错误或未提供"})
            return

        text = data.get("text", [""])[0]
        reply = respond(text)
        send_json(self, 200, {"reply": reply, "cwd": display_cwd()})

    def log_message(self, fmt, *args):
        print("[访问]", self.client_address[0], fmt % args)

PAGE = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>remote shell</title>
<style>
  * { margin:0; padding:0; box-sizing:border-box; }
  body {
    min-height:100vh; display:flex; align-items:center; justify-content:center;
    background:#04070a; padding:18px;
    font-family: "SF Mono", "Cascadia Code", "Consolas", "Courier New", monospace;
  }
  .win {
    width:100%; max-width:860px; height:min(760px, 94vh);
    display:flex; flex-direction:column;
    background:#050a05; border:1px solid #1c3a1c; border-radius:10px;
    box-shadow:0 0 0 1px #0c1a0c, 0 30px 70px rgba(0,0,0,.7), 0 0 40px rgba(0,255,100,.06);
    overflow:hidden;
  }
  .titlebar {
    display:flex; align-items:center; gap:10px; padding:9px 14px;
    background:#0a130a; border-bottom:1px solid #1c3a1c;
  }
  .d { width:12px; height:12px; border-radius:50%; display:inline-block; }
  .d.r { background:#ff5f57; } .d.y { background:#febc2e; } .d.g { background:#28c840; }
  .tl { display:flex; gap:7px; }
  .ttl { font-size:12px; color:#4ade80; letter-spacing:.5px; }
  .conn { margin-left:auto; font-size:11px; color:#16a34a; display:flex; align-items:center; gap:6px; }
  .conn .blink { width:7px; height:7px; border-radius:50%; background:#22c55e; animation:blink 1s steps(2) infinite; }
  @keyframes blink { 50% { opacity:.2; } }

  .toolbar {
    display:flex; flex-wrap:wrap; gap:6px; padding:8px 12px;
    background:#070f07; border-bottom:1px solid #14301a;
  }
  .tb {
    font-family:inherit; font-size:11px; color:#86efac; background:#0b1a0b;
    border:1px solid #1d3d1d; border-radius:5px; padding:4px 9px; cursor:pointer; transition:.12s;
  }
  .tb:hover { background:#123a12; border-color:#2f9e4f; color:#bbf7d0; }

  .term { flex:1; overflow-y:auto; padding:12px 14px; font-size:13px; line-height:1.55; color:#b9f6ca; }
  .term .out { white-space:pre-wrap; word-break:break-word; color:#9fe8b0; }
  .term .cmdline { margin-top:6px; }
  .term .prompt { color:#22c55e; font-weight:bold; }
  .term .banner { color:#4ade80; }
  .term::-webkit-scrollbar { width:10px; }
  .term::-webkit-scrollbar-thumb { background:#12301a; border-radius:5px; }

  .inputline { display:flex; align-items:center; gap:8px; padding:10px 14px;
               background:#070f07; border-top:1px solid #14301a; }
  .inputline .prompt { color:#22c55e; font-weight:bold; font-size:13px; white-space:nowrap; }
  .inputline input {
    flex:1; background:transparent; border:none; outline:none;
    color:#eafff0; font-family:inherit; font-size:13px; caret-color:#22c55e;
  }
  #passline { display:none; }
</style>
</head>
<body>
  <div class="win">
    <div class="titlebar">
      <span class="tl"><span class="d r"></span><span class="d y"></span><span class="d g"></span></span>
      <span class="ttl" id="title">ssh root@target — 80×24</span>
      <span class="conn"><span class="blink"></span>已连接</span>
    </div>

    <div class="toolbar" id="toolbar">
      <button class="tb" onclick="exec('whoami')">whoami</button>
      <button class="tb" onclick="exec('id')">id</button>
      <button class="tb" onclick="exec('hostname')">hostname</button>
      <button class="tb" onclick="exec('uname -a')">uname -a</button>
      <button class="tb" onclick="exec('pwd')">pwd</button>
      <button class="tb" onclick="exec('ls -la')">ls -la</button>
      <button class="tb" onclick="exec('cd /')">cd /</button>
      <button class="tb" onclick="exec('cd ~')">cd ~</button>
      <button class="tb" onclick="exec('cat /etc/passwd')">cat /etc/passwd</button>
      <button class="tb" onclick="exec('ip a')">ip a</button>
      <button class="tb" onclick="exec('ss -tlnp')">ss -tlnp</button>
      <button class="tb" onclick="exec('ps aux')">ps aux</button>
      <button class="tb" onclick="exec('clear')">clear</button>
    </div>

    <div class="term" id="term"></div>

    <div class="inputline" id="passline">
      <span class="prompt">passwd:</span>
      <input id="p" type="password" placeholder="访问密码" autocomplete="off">
    </div>
    <div class="inputline">
      <span class="prompt" id="prompt">root@target:~#</span>
      <input id="in" type="text" autocomplete="off" spellcheck="false"
             onkeydown="if(event.key==='Enter')exec()">
    </div>
  </div>

<script>
let token = localStorage.getItem('token') || '';
let promptStr = 'root@target:~#';
let infoUser = 'root', infoHost = 'target';
const NL = String.fromCharCode(10);

function setPrompt(cwd){
  promptStr = infoUser + '@' + infoHost + ':' + cwd + '#';
  document.getElementById('prompt').textContent = promptStr;
}

function print(text, cls){
  const term = document.getElementById('term');
  if(text === undefined || text === null || text === '') return;
  text.split(NL).forEach(function(l){
    const d = document.createElement('div');
    d.className = cls || 'out';
    d.textContent = l;
    term.appendChild(d);
  });
  term.scrollTop = term.scrollHeight;
}

function printCmd(cmd){
  const term = document.getElementById('term');
  const d = document.createElement('div');
  d.className = 'cmdline';
  const s = document.createElement('span');
  s.className = 'prompt';
  s.textContent = promptStr;
  d.appendChild(s);
  d.appendChild(document.createTextNode(' ' + cmd));
  term.appendChild(d);
  term.scrollTop = term.scrollHeight;
}

function clearTerm(){ document.getElementById('term').innerHTML = ''; }

async function exec(preset){
  const p = document.getElementById('p');
  if(p && p.value){ token = p.value; localStorage.setItem('token', token); }
  const inp = document.getElementById('in');
  const cmd = (preset !== undefined ? preset : inp.value).trim();
  if(!cmd) return;
  if(preset === undefined) inp.value = '';

  if(cmd === 'clear'){ clearTerm(); return; }

  printCmd(cmd);

  if(!token){
    document.getElementById('passline').style.display = 'flex';
    document.getElementById('p').focus();
    print('(需要访问密码)', 'banner');
    return;
  }

  try {
    const res = await fetch('/ask', {
      method:'POST',
      headers:{'Content-Type':'application/x-www-form-urlencoded','X-Auth': token},
      body:'text=' + encodeURIComponent(cmd)
    });
    const j = await res.json();
    if(res.status === 401){
      print('密码错误或未提供', 'banner');
    } else {
      if(j.reply) print(j.reply);
      if(j.cwd) setPrompt(j.cwd);
    }
  } catch(e) {
    print('连接失败: ' + e.message, 'banner');
  }
}

async function init(){
  try {
    const res = await fetch('/info');
    const info = await res.json();
    infoUser = info.user || 'root';
    infoHost = info.host || 'target';
    setPrompt(info.cwd || '~');
    document.getElementById('title').textContent = 'ssh ' + infoUser + '@' + infoHost + ' — 80×24';
    print('[+] 连接已建立', 'banner');
    print('[+] 目标: ' + infoUser + '@' + infoHost, 'banner');
    print('[+] 系统: ' + info.os + ' ' + info.kernel, 'banner');
    print('[+] IP: ' + info.ip, 'banner');
    print('[+] 运行时长: ' + info.uptime, 'banner');
    print('[+] 已获取 shell 权限', 'banner');
    print('');
  } catch(e) {
    print('无法连接目标', 'banner');
  }
}

init();
</script>
</body>
</html>"""

if __name__ == "__main__":
    server = http.server.ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"运行中：http://{HOST}:{PORT}")
    print(f"访问密码：{SECRET}")
    if SECRET == "demo123":
        print("警告：正在使用默认密码 demo123，请用 DEMO_SECRET 设置真实密码")
    if HOST == "127.0.0.1":
        print("本机已只监听 127.0.0.1，Windows 请用 SSH 隧道访问：")
        print(f"  ssh -L {PORT}:127.0.0.1:{PORT} 用户名@<该机IP> -N")
        print(f"  然后浏览器打开 http://127.0.0.1:{PORT}")
    else:
        print(f"Windows 演示访问：http://<该机IP>:{PORT}")
    if AUTO_CLOSE > 0:
        print(f"将在 {AUTO_CLOSE} 秒后自动关闭")
        timer = threading.Timer(AUTO_CLOSE, server.shutdown)
        timer.daemon = True
        timer.start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
