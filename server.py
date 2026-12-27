"""PARADOKS: personal, authenticated agent workspace. Python standard library only."""
import base64, hmac, html, json, os, platform, re, secrets, sqlite3, threading, time, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB = Path(os.environ.get("PARADOKS_DB", str(ROOT / "data.sqlite3")))
PASSWORD = os.environ.get("PARADOKS_PASSWORD") or secrets.token_urlsafe(24)
MODEL = os.environ.get("OLLAMA_MODEL", "").strip()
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

def execute(kind, prompt, description=""):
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
    if kind == "coordination" and not MODEL:
        return "Görev: "+prompt+"\n\n1. Hedefi ve teslim ölçütünü belirle.\n2. Araştırma ajanına konu başlığını gönder.\n3. Kaynak sonuçlarını incele.\n4. Gerekirse yazılım ajanından taslak iste.\n5. Sonuçları insan onayına sun.\n\nBu yerleşik plan şablonudur; diğer ajanları otomatik çalıştırmaz."
    if not MODEL:
        raise ValueError("Model bağlı değil. Sunucuda OLLAMA_MODEL ayarlanmalı.")
    system = "You are a helpful personal productivity assistant. Provide only text drafts for legitimate tasks. Do not claim to have executed any tool, command, or external action. Refuse harmful or unauthorized activity. Respond in Turkish unless asked otherwise."
    data = json_request("http://127.0.0.1:11434/api/chat",{"model":MODEL,"stream":False,"messages":[{"role":"system","content":system},{"role":"user","content":("Ajan açıklaması: "+description+"\nGörev: "+prompt) if description else prompt}],"options":{"num_ctx":2048,"num_predict":512}},timeout=120)
    return data["message"]["content"][:30000]

def run_task(task_id, kind, prompt, description=""):
    try:
        result, status = execute(kind,prompt,description), "done"
    except Exception as e:
        result, status = ("İşlem tamamlanamadı: "+str(e))[:600], "error"
    with db() as c:
        c.execute("UPDATE tasks SET status=?, result=? WHERE id=?",(status,result,task_id))

class Handler(BaseHTTPRequestHandler):
    def respond(self, status, body, content_type="application/json"):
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
        if status==401:
            self.send_header("WWW-Authenticate",'Basic realm="PARADOKS", charset="UTF-8"')
        self.end_headers()
        self.wfile.write(body)
    def auth(self):
        try:
            scheme, value=self.headers.get("Authorization","").split()
            valid=scheme.lower()=="basic" and hmac.compare_digest(base64.b64decode(value,validate=True),("admin:"+PASSWORD).encode())
        except Exception:
            valid=False
        if not valid: self.respond(401,{"error":"Giriş gerekli."})
        return valid
    def do_GET(self):
        if not self.auth(): return
        path=urllib.parse.urlsplit(self.path).path
        if path=="/": return self.respond(200,(ROOT/"index.html").read_bytes(),"text/html; charset=utf-8")
        if path=="/api/state":
            with db() as c:
                return self.respond(200,{"agents":[dict(x) for x in c.execute("SELECT * FROM agents ORDER BY id")],"tasks":[dict(x) for x in c.execute("SELECT * FROM tasks ORDER BY id DESC LIMIT 100")],"model":MODEL or None})
        self.respond(404,{"error":"Bulunamadı."})
    def do_POST(self):
        if not self.auth(): return
        # JSON-only same-origin requests; no cross-origin CORS support.
        if self.headers.get("Sec-Fetch-Site") not in (None,"same-origin","none") or self.headers.get("Content-Type","").split(";")[0]!="application/json":
            return self.respond(403,{"error":"İstek reddedildi."})
        try:
            size=int(self.headers.get("Content-Length","0"))
            if not 0<size<=20000: raise ValueError("İstek boyutu geçersiz.")
            body=json.loads(self.rfile.read(size))
            path=urllib.parse.urlsplit(self.path).path
            with db() as c:
                if path=="/api/agents":
                    name=str(body.get("name","")).strip(); kind=body.get("kind"); desc=str(body.get("description","")).strip()
                    if not name or len(name)>60 or kind not in TYPES or len(desc)>500: raise ValueError("Ajan bilgileri geçersiz.")
                    if body.get("id"):
                        c.execute("UPDATE agents SET name=?,kind=?,description=? WHERE id=?",(name,kind,desc,int(body["id"])))
                    else:
                        c.execute("INSERT INTO agents(name,kind,description) VALUES(?,?,?)",(name,kind,desc))
                elif path=="/api/agents/delete":
                    c.execute("DELETE FROM agents WHERE id=?",(int(body["id"]),))
                elif path=="/api/tasks":
                    agent=c.execute("SELECT * FROM agents WHERE id=?",(int(body["agent"]),)).fetchone()
                    prompt=str(body.get("prompt","")).strip()
                    if not agent or not prompt or len(prompt)>8000: raise ValueError("Ajan ve görev gerekli.")
                    c.execute("BEGIN IMMEDIATE")
                    if c.execute("SELECT COUNT(*) FROM tasks WHERE status='running'").fetchone()[0]>=2: raise ValueError("İki görev zaten çalışıyor.")
                    task_id=c.execute("INSERT INTO tasks(agent,prompt,status,result,created) VALUES(?,?,'running','',?)",(agent["name"],prompt,int(time.time()))).lastrowid
                    c.commit()
                    threading.Thread(target=run_task,args=(task_id,agent["kind"],prompt,agent["description"]),daemon=True).start()
                else: return self.respond(404,{"error":"Bulunamadı."})
            self.respond(200,{"ok":True})
        except (ValueError,TypeError,KeyError,sqlite3.Error) as e:
            self.respond(400,{"error":str(e)[:300]})

if __name__=="__main__":
    init()
    if not os.environ.get("PARADOKS_PASSWORD"):
        print("Kullanıcı: admin | Geçici parola:",PASSWORD,flush=True)
    port=int(os.environ.get("PORT","8000"))
    print(f"PARADOKS çalışıyor: {port}",flush=True)
    ThreadingHTTPServer((os.environ.get("HOST","127.0.0.1"),port),Handler).serve_forever()
