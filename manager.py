"""Bounded manager: persistent history, delegation, reviewed tools, reversible configuration."""
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

CATALOG = {
    "text": ("Metin analizi", "Yerel kelime, karakter ve satır sayımı."),
    "json": ("JSON doğrulama", "JSON verisini doğrular ve biçimlendirir."),
}
MODELS = [
    {"name":"Qwen / Ollama","status":"Yerel mevcut model"},
    {"name":"Gemini","status":"API anahtarı ve ücretsiz kota doğrulaması gerekli"},
    {"name":"GPT","status":"API erişimi gerekli; ChatGPT aboneliği API kredisi değildir"},
    {"name":"DeepSeek / Llama","status":"Yerel model kapasitesi ve lisans incelenmeli"},
]
BASE_KINDS = {"research","browser","code","terminal","coordination"}

def init(c):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS manager_memory(id INTEGER PRIMARY KEY, created INTEGER NOT NULL, kind TEXT NOT NULL, content TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS manager_changes(id INTEGER PRIMARY KEY, created INTEGER NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL, rolled_back INTEGER NOT NULL DEFAULT 0);
    CREATE TABLE IF NOT EXISTS manager_tools(kind TEXT PRIMARY KEY);
    CREATE TABLE IF NOT EXISTS manager_settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
    """)
    if not c.execute("SELECT 1 FROM metadata WHERE key='manager_v1'").fetchone():
        c.execute("INSERT INTO agents(name,kind,description) VALUES('Yönetici','manager','Sohbet, görev dağıtımı, hafıza ve geliştirme merkezi.')")
        c.execute("INSERT INTO metadata VALUES('manager_v1')")
    c.execute("INSERT OR IGNORE INTO manager_settings VALUES('auto','0')")

def remember(c, kind, content):
    c.execute("INSERT INTO manager_memory(created,kind,content) VALUES(?,?,?)",(int(time.time()),kind,str(content)[:12000]))

def event(c, kind, payload):
    return c.execute("INSERT INTO manager_changes(created,kind,payload) VALUES(?,?,?)",(int(time.time()),kind,json.dumps(payload,ensure_ascii=False))).lastrowid

def status(c):
    tools = {r[0] for r in c.execute("SELECT kind FROM manager_tools")}
    return {
        "tools":[{"kind":k,"name":v[0],"description":v[1],"active":k in tools} for k,v in CATALOG.items()],
        "models":MODELS,
        "memory":[dict(r) for r in c.execute("SELECT * FROM manager_memory ORDER BY id DESC LIMIT 15")],
        "changes":[dict(r) for r in c.execute("SELECT id,created,kind,rolled_back,payload FROM manager_changes ORDER BY id DESC LIMIT 20")],
        "auto":c.execute("SELECT value FROM manager_settings WHERE key='auto'").fetchone()[0]=="1",
    }

def allowed(c, kind):
    return kind in BASE_KINDS or (kind in CATALOG and c.execute("SELECT 1 FROM manager_tools WHERE kind=?",(kind,)).fetchone() is not None)

def create(c, name, kind, desc=""):
    name, desc = str(name).strip(), str(desc).strip()
    if not name or len(name)>60 or len(desc)>500 or not allowed(c,kind):
        raise ValueError("Geçerli ad ve etkin yetenek gerekli.")
    if c.execute("SELECT 1 FROM agents WHERE name=? COLLATE NOCASE",(name,)).fetchone():
        raise ValueError("Bu isimde ajan var.")
    if c.execute("SELECT COUNT(*) FROM agents").fetchone()[0]>=50:
        raise ValueError("50 ajan sınırı.")
    agent_id=c.execute("INSERT INTO agents(name,kind,description) VALUES(?,?,?)",(name,kind,desc)).lastrowid
    event(c,"agent",{"id":agent_id,"name":name,"kind":kind,"description":desc})
    remember(c,"ajan",name+" oluşturuldu.")
    return agent_id

def acquire(c, kind):
    if kind not in CATALOG: raise ValueError("Araç doğrulanmış katalogda yok.")
    if c.execute("INSERT OR IGNORE INTO manager_tools VALUES(?)",(kind,)).rowcount:
        event(c,"tool",{"kind":kind})
        remember(c,"araç",CATALOG[kind][0]+" etkinleştirildi.")

def rollback(c, change_id):
    row=c.execute("SELECT * FROM manager_changes WHERE id=? AND rolled_back=0",(int(change_id),)).fetchone()
    if not row: raise ValueError("Geri alınabilir işlem bulunamadı.")
    p=json.loads(row["payload"])
    if row["kind"]=="agent":
        a=c.execute("SELECT * FROM agents WHERE id=?",(p["id"],)).fetchone()
        if not a or any(a[k]!=p[k] for k in ("name","kind","description")):
            raise ValueError("Ajan daha sonra değişmiş; geri alma iptal edildi.")
        c.execute("DELETE FROM agents WHERE id=?",(p["id"],))
        if c.execute("SELECT 1 FROM sqlite_master WHERE name='ai_assignments'").fetchone(): c.execute("DELETE FROM ai_assignments WHERE agent_id=?",(p["id"],))
    elif row["kind"]=="tool":
        if c.execute("SELECT 1 FROM agents WHERE kind=?",(p["kind"],)).fetchone():
            raise ValueError("Önce bu aracı kullanan ajanları kaldır.")
        c.execute("DELETE FROM manager_tools WHERE kind=?",(p["kind"],))
    else: raise ValueError("Bilinmeyen işlem.")
    c.execute("UPDATE manager_changes SET rolled_back=1 WHERE id=?",(row["id"],))
    remember(c,"geri alma","İşlem #"+str(row["id"])+" geri alındı.")

def use_tool(kind,prompt):
    if kind=="text":
        return f"Karakter: {len(prompt)}\nKelime: {len(prompt.split())}\nSatır: {len(prompt.splitlines())}"
    if kind=="json":
        return json.dumps(json.loads(prompt),ensure_ascii=False,indent=2)[:12000]
    raise ValueError("Bilinmeyen araç.")

def tests(root):
    # Runs only the installed, trusted project tests, never model-produced code.
    with tempfile.TemporaryDirectory() as tmp:
        env={"PATH":os.defpath,"HOME":tmp,"PARADOKS_DB":str(Path(tmp)/"test.db"),"PYTHONIOENCODING":"utf-8"}
        p=subprocess.run([sys.executable,"-m","unittest","-q"],cwd=root,env=env,capture_output=True,text=True,timeout=45)
    return ("TEST OK" if p.returncode==0 else "TEST BAŞARISIZ")+"\n"+(p.stderr+p.stdout)[-1600:]

def audit(c):
    agents=c.execute("SELECT COUNT(*) FROM agents").fetchone()[0]
    states=dict(c.execute("SELECT status,COUNT(*) FROM tasks GROUP BY status").fetchall())
    report=f"{agents} ajan. Tamamlanan: {states.get('done',0)}. Hatalı: {states.get('error',0)}. Çalışan: {states.get('running',0)}."
    if states.get("error"): report+=" Hatalı görevleri incele; gerekirse yeni görev aç."
    remember(c,"denetim",report)
    return report

def run(db, execute, model, root, prompt, delegate=None):
    prompt=prompt.strip()
    if prompt.startswith("/otomatik "):
        goal=prompt[10:].strip()
        if not goal: raise ValueError("Hedef gerekli.")
        lower=goal.lower()
        if goal.startswith(("https://tr.wikipedia.org/wiki/","https://en.wikipedia.org/wiki/")): kind="browser"
        elif any(word in lower for word in ("kod","python","yazılım","javascript","html")): kind="code"
        elif any(word in lower for word in ("sunucu","ortam bilgisi","sistem durumu")): kind="terminal"
        elif any(word in lower for word in ("araştır","wikipedia","bilgi bul")): kind="research"
        else: kind="coordination"
        result=run(db,execute,model,root,"/gorev "+kind+" | "+goal,delegate=delegate)
        return "Otomatik seçilen yetenek: "+kind+"\n"+result
    if prompt=="/test":
        result=tests(root)
    elif prompt=="/denetim":
        with db() as c: return audit(c)
    elif prompt.startswith("/ajan "):
        parts=prompt[6:].split("|",2)
        if len(parts)<2: raise ValueError("Kullanım: /ajan Ad | yetenek | açıklama")
        with db() as c:
            i=create(c,parts[0].strip(),parts[1].strip(),parts[2].strip() if len(parts)>2 else "")
        result=f"Yeni ajan oluşturuldu: #{i}"
    elif prompt.startswith("/gorev "):
        parts=prompt[7:].split("|",1)
        if len(parts)!=2: raise ValueError("Kullanım: /gorev research | konu")
        kind,goal=map(str.strip,parts)
        if not goal: raise ValueError("Görev gerekli.")
        with db() as c:
            c.execute("BEGIN IMMEDIATE")
            if c.execute("SELECT COUNT(*) FROM tasks WHERE status='running'").fetchone()[0]>=2:
                raise ValueError("İki görev yuvası dolu. Diğer görev bitince yeniden dene.")
            if not allowed(c,kind): raise ValueError("Yetenek etkin değil.")
            row=c.execute("SELECT * FROM agents WHERE kind=? ORDER BY id LIMIT 1",(kind,)).fetchone()
            if not row:
                i=create(c,"Yönetici "+kind,kind,"Yönetici tarafından oluşturuldu.")
                row=c.execute("SELECT * FROM agents WHERE id=?",(i,)).fetchone()
            child=c.execute("INSERT INTO tasks(agent,prompt,status,result,created) VALUES(?,?,'running','',?)",(row["name"],goal,int(time.time()))).lastrowid
        try:
            result=use_tool(kind,goal) if kind in CATALOG else (delegate(kind,goal,row["description"],row["id"]) if delegate else execute(kind,goal,row["description"]))
            state="done"
        except Exception as e:
            result=str(e)[:600];state="error"
        with db() as c:
            c.execute("UPDATE tasks SET status=?,result=? WHERE id=?",(state,result,child))
        result=f"{row['name']} / Görev #{child} ({state})\n"+result
    elif prompt.startswith("/gelistir"):
        check=tests(root)
        if model:
            result=check+"\n\nKod geliştirme TASLAĞI (uygulanmadı):\n"+execute("code","PARADOKS mevcut Python/SQLite ajan paneli için küçük, güvenli bir iyileştirme ve test taslağı öner. Test özeti: "+check[-500:]+"\nİstek: "+prompt[9:],"Kod önerisi; otomatik kaynak kodu yazma veya çalıştırma yok.")
        else: result=check+"\nModel yok; kod taslağı oluşturulamadı."
    else:
        if not model: raise ValueError("Sohbet için yerel model bağlantısı gerekli.")
        with db() as c:
            recent=[r[0] for r in c.execute("SELECT content FROM manager_memory WHERE kind IN ('sohbet','not') ORDER BY id DESC LIMIT 3")]
        context="\n".join(reversed(recent))[-1500:]
        result=execute("coordination","Kullanıcı ile doğal Türkçe sohbet et. Sadece gerçekten tamamlanan işlemleri tamamlandı olarak söyle.\nÖnceki sohbet notları:\n"+context+"\nKullanıcı: "+prompt,"PARADOKS yönetici ve sohbet asistanı")
    with db() as c: remember(c,"sohbet" if not prompt.startswith("/") else "görev","Kullanıcı: "+prompt+"\nYönetici: "+result)
    return result
