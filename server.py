"""PARADOKS: personal, authenticated agent workspace. Python standard library only."""
import base64, hmac, html, json, os, platform, re, secrets, sqlite3, threading, time, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from pathlib import Path
import manager
import providers

ROOT = Path(__file__).resolve().parent
DB = Path(os.environ.get("PARADOKS_DB", str(ROOT / "data.sqlite3")))
PASSWORD = os.environ.get("PARADOKS_PASSWORD") or secrets.token_urlsafe(24)
MODEL = os.environ.get("OLLAMA_MODEL", "").strip()
SESSION_KEY = secrets.token_bytes(32)
SESSION_TTL = 12 * 3600
LOGIN_LOCK = threading.Lock()
LOGIN_ATTEMPTS = []
LOGIN_PAGE = """<!doctype html><html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>PARADOKS AI | Giriş</title><style>
*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;padding:24px;background:#0a101c;color:#f0f4ff;font:16px/1.5 system-ui,sans-serif}main{width:min(100%,420px);background:#131d2c;border:1px solid #27364a;border-radius:18px;padding:26px}h1{font-size:26px;margin:0 0 24px;letter-spacing:.04em}h1 span{color:#85f0c8}label{display:block;margin-top:14px;color:#c9d6e8}input,button{display:block;width:100%;font:inherit;border:1px solid #27364a;border-radius:10px;padding:13px;margin-top:7px}input{color:#f0f4ff;background:#0e1725}button{margin-top:22px;background:#85f0c8;color:#09251c;font-weight:750;cursor:pointer}p{color:#ff9c9c;margin:12px 0 0}
</style></head><body><main><h1>PARADOKS <span>AI</span></h1><form method="post" action="/login"><label for="username">Kullanıcı adı</label><input id="username" name="username" value="admin" autocomplete="username" required><label for="password">Şifre</label><input id="password" name="password" type="password" autocomplete="current-password" required><button type="submit">Giriş yap</button></form><p role="status">__ERROR__</p></main></body></html>"""
def session_token():
    payload = str(int(time.time()) + SESSION_TTL) + "." + secrets.token_urlsafe(16)
    return payload + "." + hmac.new(SESSION_KEY,payload.encode(),"sha256").hexdigest()

def valid_session(value):
    try:
        expires, nonce, signature = value.split(".")
        payload = expires + "." + nonce
        expected = hmac.new(SESSION_KEY,payload.encode(),"sha256").hexdigest()
        return int(expires) >= time.time() and hmac.compare_digest(signature,expected)
    except (ValueError,TypeError):
        return False
AGENTS = [
    ("Araştırma", "research", "Wikipedia'da açık bilgi ara."),
    ("Tarayıcı", "browser", "Kamuya açık Wikipedia sayfasını oku."),
    ("Yazılım", "code", "Kod ve test taslağı oluştur (model bağlantısı gerekir)."),
    ("Terminal", "terminal", "Uygulamanın kendi ortam bilgilerini raporla."),
    ("Koordinasyon", "coordination", "Görevi uygulanabilir alt adımlara ayır."),
]
TYPES = {a[1] for a in AGENTS}

def db():
    c = sqlite3.connect(DB, timeout=10)
    c.row_factory = sqlite3.Row
    return c

def init():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS agents(id INTEGER PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL, description TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY, agent TEXT NOT NULL, prompt TEXT NOT NULL, status TEXT NOT NULL, result TEXT NOT NULL, created INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY);
        """)
        if not c.execute("SELECT 1 FROM metadata WHERE key='initialized'").fetchone():
            c.executemany("INSERT INTO agents(name,kind,description) VALUES(?,?,?)", AGENTS)
            c.execute("INSERT INTO metadata VALUES('initialized')")
        manager.init(c)
        providers.init(c)
        c.execute("UPDATE tasks SET status='error',result='Sunucu yeniden başlatıldı.' WHERE status='running'")

def json_request(url, payload=None, timeout=20):
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None
    req = urllib.request.Request(url, data=None if payload is None else json.dumps(payload).encode(), headers={"User-Agent":"ParadoksPersonalWorkspace/1.0 (public article reader)","Content-Type":"application/json"})
    with urllib.request.build_opener(NoRedirect).open(req, timeout=timeout) as r:
        return json.loads(r.read(1000000))

def wiki(params, lang="tr"):
    return json_request("https://" + lang + ".wikipedia.org/w/api.php?" + urllib.parse.urlencode({"format":"json","formatversion":2,**params}))

def execute(kind, prompt, description="", selection=None):
    pid,chosen=selection or ("local","")
    if kind == "manager":
        return manager.run(db,lambda k,p,d="":execute(k,p,d,selection),MODEL or (chosen if providers.active(pid,chosen) else ""),ROOT,prompt,delegate=delegate_agent)
    if kind in manager.CATALOG:
        with db() as c:
            if not manager.allowed(c,kind): raise ValueError("Araç etkin değil.")
        return manager.use_tool(kind,prompt)
    if kind == "terminal":
        return f"Platform: {platform.system()}\nPython: {platform.python_version()}\nUygulama: PARADOKS\nVeritabanı: SQLite\nModel: {'Ollama yapılandırıldı' if MODEL else 'Bağlı değil'}\nBu ajan kabuk komutu veya dış sistem işlemi yürütmez."
    if kind == "research":
        data = wiki({"action":"query","list":"search","srsearch":prompt,"srlimit":5})
        rows = data.get("query",{}).get("search",[])
        return "\n\n".join(x["title"]+"\n"+html.unescape(re.sub(r"<[^>]*>","",x.get("snippet","")))+"\nhttps://tr.wikipedia.org/?curid="+str(x["pageid"]) for x in rows) or "Sonuç bulunamadı."
    if kind == "browser":
        u = urllib.parse.urlsplit(prompt.strip())
        if u.scheme != "https" or u.netloc not in ("tr.wikipedia.org","en.wikipedia.org") or not u.path.startswith("/wiki/") or u.query or u.fragment:
            raise ValueError("https://tr.wikipedia.org/wiki/... veya https://en.wikipedia.org/wiki/... bağlantısı gir.")
        title = urllib.parse.unquote(u.path[len("/wiki/"):])
        data = wiki({"action":"query","prop":"extracts","explaintext":1,"exintro":1,"titles":title,"redirects":1},u.netloc[:2])
        page = data.get("query",{}).get("pages",[{}])[0]
        return page.get("title",title)+"\n"+prompt+"\n\n"+(page.get("extract") or "İçerik bulunamadı.")[:12000]
    if kind == "coordination" and not MODEL and pid=="local":
        return "Görev: "+prompt+"\n\n1. Hedefi ve teslim ölçütünü belirle.\n2. Araştırma ajanına konu başlığını gönder.\n3. Kaynak sonuçlarını incele.\n4. Gerekirse yazılım ajanından taslak iste.\n5. Sonuçları insan onayına sun.\n\nBu yerleşik plan şablonudur; diğer ajanları otomatik çalıştırmaz."
    system = "You are a helpful personal productivity assistant. Provide only text drafts for legitimate tasks. Do not claim to have executed any tool, command, or external action. Refuse harmful or unauthorized activity. Respond in Turkish unless asked otherwise."
    messages=[{"role":"system","content":system},{"role":"user","content":("Ajan açıklaması: "+description+"\nGörev: "+prompt) if description else prompt}]
    notice=""
    if pid!="local":
        try:
            return "["+providers.CATALOG[pid][0]+" · "+chosen+"]\n"+providers.chat(pid,chosen,messages)
        except providers.ProviderError as e:
            if e.status not in (402,429,503) or not MODEL: raise
            notice="[Ücretsiz API kotası/erişimi doldu; yerel Ollama kullanıldı.]\n"
    if not MODEL: raise ValueError("Yerel model bağlı değil.")
    data = json_request("http://127.0.0.1:11434/api/chat",{"model":MODEL,"stream":False,"messages":messages,"options":{"num_ctx":2048,"num_predict":512}},timeout=120)
    return notice+data["message"]["content"][:30000]

def delegate_agent(kind,prompt,description,agent_id):
    with db() as c: selection=providers.assignment(c,agent_id)
    return execute(kind,prompt,description,selection)

def run_task(task_id, kind, prompt, description="", selection=None):
    try:
        result, status = execute(kind,prompt,description,selection), "done"
    except Exception as e:
        result, status = ("İşlem tamamlanamadı: "+str(e))[:600], "error"
    with db() as c:
        c.execute("UPDATE tasks SET status=?, result=? WHERE id=?",(status,result,task_id))

class Handler(BaseHTTPRequestHandler):
    def respond(self, status, body, content_type="application/json", headers=None):
        if not isinstance(body,bytes):
            body=json.dumps(body,ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type",content_type)
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Content-Security-Policy","default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        for key,value in (headers or {}).items():
            self.send_header(key,value)
        self.end_headers()
        self.wfile.write(body)
    def authenticated(self):
        try:
            cookies=SimpleCookie(self.headers.get("Cookie",""))
            if "__Host-paradoks" in cookies and valid_session(cookies["__Host-paradoks"].value):
                return True
        except Exception:
            pass
        try:
            scheme, value=self.headers.get("Authorization","").split()
            return scheme.lower()=="basic" and hmac.compare_digest(base64.b64decode(value,validate=True),("admin:"+PASSWORD).encode())
        except Exception:
            return False
    def auth(self):
        valid=self.authenticated()
        if not valid: self.respond(401,{"error":"Giriş gerekli."})
        return valid
    def login_page(self,error="",status=200):
        self.respond(status,LOGIN_PAGE.replace("__ERROR__",html.escape(error)).encode(),"text/html; charset=utf-8")
    def login(self):
        if self.headers.get("Sec-Fetch-Site") not in (None,"same-origin","none") or self.headers.get("Content-Type","").split(";")[0]!="application/x-www-form-urlencoded":
            return self.login_page("İstek reddedildi.",403)
        try:
            count=int(self.headers.get("Content-Length","0"))
            if not 0<count<=4096: raise ValueError()
            values=urllib.parse.parse_qs(self.rfile.read(count).decode())
            username=values.get("username",[""])[0]
            password=values.get("password",[""])[0]
        except (ValueError,UnicodeError):
            return self.login_page("Geçersiz giriş.",400)
        with LOGIN_LOCK:
            now=time.monotonic()
            LOGIN_ATTEMPTS[:]=[t for t in LOGIN_ATTEMPTS if now-t<60]
            if len(LOGIN_ATTEMPTS)>=10:
                return self.login_page("Çok fazla deneme. Bir dakika bekle.",429)
            if not (hmac.compare_digest(username.encode(),b"admin") and hmac.compare_digest(password.encode(),PASSWORD.encode())):
                LOGIN_ATTEMPTS.append(now)
                return self.login_page("Kullanıcı adı veya şifre yanlış.",401)
            LOGIN_ATTEMPTS.clear()
        cookie="__Host-paradoks="+session_token()+"; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age="+str(SESSION_TTL)
        self.respond(303,b"","text/plain",{"Location":"/","Set-Cookie":cookie})
    def do_GET(self):
        path=urllib.parse.urlsplit(self.path).path
        if path=="/":
            if not self.authenticated(): return self.login_page()
            return self.respond(200,(ROOT/"index.html").read_bytes(),"text/html; charset=utf-8")
        if not self.auth(): return
        if path=="/api/state":
            with db() as c:
                return self.respond(200,{"agents":[dict(x) for x in c.execute("SELECT * FROM agents ORDER BY id")],"tasks":[dict(x) for x in c.execute("SELECT * FROM tasks ORDER BY id DESC LIMIT 100")],"model":MODEL or None,"manager":manager.status(c),"providers":providers.status(),"assignments":[dict(x) for x in c.execute("SELECT * FROM ai_assignments")]})
        self.respond(404,{"error":"Bulunamadı."})
    def do_POST(self):
        if urllib.parse.urlsplit(self.path).path=="/login": return self.login()
        if not self.auth(): return
        # JSON-only same-origin requests; no cross-origin CORS support.
        if self.headers.get("Sec-Fetch-Site") not in (None,"same-origin","none") or self.headers.get("Content-Type","").split(";")[0]!="application/json":
            return self.respond(403,{"error":"İstek reddedildi."})
        try:
            size=int(self.headers.get("Content-Length","0"))
            if not 0<size<=20000: raise ValueError("İstek boyutu geçersiz.")
            body=json.loads(self.rfile.read(size))
            if not isinstance(body,dict): raise ValueError("İstek geçersiz.")
            path=urllib.parse.urlsplit(self.path).path
            if path=="/api/providers/models":
                pid=body["provider"]
                if pid not in providers.CATALOG: raise ValueError("Bilinmeyen sağlayıcı.")
                rows=providers.models(pid,refresh=True)
                return self.respond(200,{"models":[{"id":r["id"],"free":pid=="openrouter" and providers.zero_model(r)} for r in rows]})
            with db() as c:
                if path=="/api/providers/save":
                    providers.save(body["provider"],body.get("key",""),body.get("endpoint",""))
                elif path=="/api/providers/remove":
                    providers.remove(body["provider"])
                    c.execute("DELETE FROM ai_assignments WHERE provider=?",(body["provider"],))
                elif path=="/api/providers/free":
                    providers.select_free(body["provider"],body["model"],body.get("confirmed",False))
                elif path=="/api/providers/assign":
                    providers.assign(c,int(body["agent"]),body["provider"],body.get("model",""))
                elif path=="/api/agents":
                    name=str(body.get("name","")).strip(); kind=body.get("kind"); desc=str(body.get("description","")).strip()
                    if not name or len(name)>60 or not manager.allowed(c,kind) or len(desc)>500: raise ValueError("Ajan bilgileri geçersiz.")
                    if body.get("id"):
                        c.execute("UPDATE agents SET name=?,kind=?,description=? WHERE id=? AND kind!='manager'",(name,kind,desc,int(body["id"])))
                    else:
                        c.execute("INSERT INTO agents(name,kind,description) VALUES(?,?,?)",(name,kind,desc))
                elif path=="/api/agents/delete":
                    c.execute("DELETE FROM agents WHERE id=? AND kind!='manager'",(int(body["id"]),))
                    c.execute("DELETE FROM ai_assignments WHERE agent_id NOT IN (SELECT id FROM agents)")
                elif path=="/api/manager/tool":
                    manager.acquire(c,body["kind"])
                elif path=="/api/manager/rollback":
                    manager.rollback(c,body["id"])
                elif path=="/api/manager/auto":
                    c.execute("UPDATE manager_settings SET value=? WHERE key='auto'",("1" if body.get("enabled") is True else "0",))
                elif path=="/api/manager/note":
                    note=str(body.get("note","")).strip()
                    if not note or len(note)>2000: raise ValueError("Not gerekli (en çok 2000 karakter).")
                    manager.remember(c,"not",note)
                elif path=="/api/tasks":
                    agent=c.execute("SELECT * FROM agents WHERE id=?",(int(body["agent"]),)).fetchone()
                    prompt=str(body.get("prompt","")).strip()
                    if not agent or not prompt or len(prompt)>8000: raise ValueError("Ajan ve görev gerekli.")
                    c.execute("BEGIN IMMEDIATE")
                    if c.execute("SELECT COUNT(*) FROM tasks WHERE status='running'").fetchone()[0]>=2: raise ValueError("İki görev zaten çalışıyor.")
                    task_id=c.execute("INSERT INTO tasks(agent,prompt,status,result,created) VALUES(?,?,'running','',?)",(agent["name"],prompt,int(time.time()))).lastrowid
                    selection=providers.assignment(c,agent["id"])
                    c.commit()
                    threading.Thread(target=run_task,args=(task_id,agent["kind"],prompt,agent["description"],selection),daemon=True).start()
                else: return self.respond(404,{"error":"Bulunamadı."})
            self.respond(200,{"ok":True})
        except (ValueError,TypeError,KeyError,sqlite3.Error) as e:
            self.respond(400,{"error":str(e)[:300]})

def auto_audit():
    while True:
        time.sleep(1800)
        try:
            with db() as c:
                if c.execute("SELECT value FROM manager_settings WHERE key='auto'").fetchone()[0]=="1":
                    manager.audit(c)
        except sqlite3.Error:
            pass

if __name__=="__main__":
    init()
    threading.Thread(target=auto_audit,daemon=True).start()
    if not os.environ.get("PARADOKS_PASSWORD"):
        print("Kullanıcı: admin | Geçici parola:",PASSWORD,flush=True)
    port=int(os.environ.get("PORT","8000"))
    print(f"PARADOKS çalışıyor: {port}",flush=True)
    ThreadingHTTPServer((os.environ.get("HOST","127.0.0.1"),port),Handler).serve_forever()
