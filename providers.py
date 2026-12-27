"""Private, free-first text model adapters. No SDKs, no redirects, no key disclosure."""
import ipaddress
import json
import os
import re
import socket
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from decimal import Decimal, InvalidOperation
from pathlib import Path

# Base URLs are deliberately immutable for named providers.
CATALOG = {
    "openai": ("OpenAI", "https://api.openai.com/v1", "https://platform.openai.com/api-keys"),
    "gemini": ("Gemini", "https://generativelanguage.googleapis.com/v1beta/openai", "https://aistudio.google.com/apikey"),
    "claude": ("Claude", "https://api.anthropic.com/v1", "https://console.anthropic.com/settings/keys"),
    "deepseek": ("DeepSeek", "https://api.deepseek.com/v1", "https://platform.deepseek.com/api_keys"),
    "grok": ("Grok / xAI", "https://api.x.ai/v1", "https://console.x.ai/"),
    "qwen": ("Qwen / DashScope (international)", "https://dashscope-intl.aliyuncs.com/compatible-mode/v1", "https://modelstudio.console.alibabacloud.com/"),
    "mistral": ("Mistral", "https://api.mistral.ai/v1", "https://console.mistral.ai/"),
    "kimi": ("Kimi / Moonshot", "https://api.moonshot.ai/v1", "https://platform.moonshot.ai/"),
    "glm": ("GLM / Z.ai", "https://api.z.ai/api/paas/v4", "https://z.ai/"),
    "perplexity": ("Perplexity", "https://api.perplexity.ai", "https://www.perplexity.ai/account/api"),
    "openrouter": ("OpenRouter", "https://openrouter.ai/api/v1", "https://openrouter.ai/keys"),
    "groq": ("Groq", "https://api.groq.com/openai/v1", "https://console.groq.com/keys"),
    "huggingface": ("Hugging Face", "https://router.huggingface.co/v1", "https://huggingface.co/settings/tokens"),
    "together": ("Together AI", "https://api.together.xyz/v1", "https://api.together.ai/"),
    "nvidia": ("NVIDIA NIM", "https://integrate.api.nvidia.com/v1", "https://build.nvidia.com/"),
    "custom": ("Özel OpenAI uyumlu API", "", ""),
}
# Only providers with a free-only account or trial option may be manually activated.
# Other adapters remain ready for metadata and future policy changes, not paid inference.
ACCOUNT_FREE = {"gemini", "groq", "huggingface", "nvidia", "mistral", "custom"}
LOCK = threading.RLock()
CACHE = {}
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:/@+-]{0,199}$")

class ProviderError(ValueError):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status=status

def vault_path():
    return Path(os.environ.get("PARADOKS_PROVIDER_VAULT", str(Path(os.environ.get("XDG_CONFIG_HOME", str(Path.home()/".config")))/"paradoks"/"providers.json")))

def _read():
    p=vault_path()
    if not p.exists(): return {}
    if p.is_symlink() or p.stat().st_mode & 0o077:
        raise ProviderError("API anahtar dosyasının izinleri güvenli değil.")
    with p.open(encoding="utf-8") as f: return json.load(f)

def _write(data):
    p=vault_path()
    p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=p.parent,prefix=".providers-")
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as out:
            json.dump(data,out,ensure_ascii=False)
            out.flush(); os.fsync(out.fileno())
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def _custom_endpoint(value):
    u=urllib.parse.urlsplit(str(value).strip().rstrip("/"))
    allowed={x.strip().lower() for x in os.environ.get("PARADOKS_CUSTOM_API_HOSTS","").split(",") if x.strip()}
    if (u.scheme!="https" or not u.hostname or u.hostname.lower() not in allowed or
        u.username or u.password or u.query or u.fragment or u.port not in (None,443) or
        not re.fullmatch(r"/[A-Za-z0-9_./-]*",u.path) or ".." in u.path.split("/")):
        raise ProviderError("Özel API: HTTPS ve sunucuda izin verilen tam alan adı zorunlu.")
    return u.geturl()

def _base(pid, cfg):
    if pid not in CATALOG: raise ProviderError("Bilinmeyen sağlayıcı.")
    return _custom_endpoint(cfg.get("endpoint","")) if pid=="custom" else CATALOG[pid][1]

def status():
    with LOCK:
        data=_read()
        return [{"id":pid,"name":name,"url":link,"endpoint":data.get(pid,{}).get("endpoint","") if pid=="custom" else base,
                 "configured":bool(data.get(pid,{}).get("key")),"free_model":data.get(pid,{}).get("free_model",""),
                 "account_free_available":pid in ACCOUNT_FREE,
                 "free_confirmed":bool(data.get(pid,{}).get("confirmed")),
                 "models":[{"id":x["id"],"free":zero_model(x) if pid=="openrouter" else False} for x in CACHE.get(pid,(0,[]))[1]]}
                for pid,(name,base,link) in CATALOG.items()]

def config(pid):
    with LOCK: return dict(_read().get(pid,{}))

def save(pid, key="", endpoint=""):
    if pid not in CATALOG: raise ProviderError("Bilinmeyen sağlayıcı.")
    key=str(key).strip()
    if key and (len(key)>4096 or not key.isascii() or any(ch.isspace() or ord(ch)<32 for ch in key)):
        raise ProviderError("API anahtar biçimi geçersiz.")
    with LOCK:
        all_data=_read(); old=all_data.get(pid,{}); cfg=dict(old)
        if pid=="custom": cfg["endpoint"]=_custom_endpoint(endpoint or old.get("endpoint",""))
        if key: cfg["key"]=key
        if not cfg.get("key"): raise ProviderError("API anahtarı gerekli.")
        if key or cfg.get("endpoint")!=old.get("endpoint"):
            cfg.pop("free_model",None);cfg.pop("confirmed",None)
        all_data[pid]=cfg;_write(all_data);CACHE.pop(pid,None)

def remove(pid):
    if pid not in CATALOG: raise ProviderError("Bilinmeyen sağlayıcı.")
    with LOCK:
        all_data=_read();all_data.pop(pid,None);_write(all_data);CACHE.pop(pid,None)

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def _request(pid, cfg, route, payload=None):
    if not cfg.get("key"): raise ProviderError("Önce API anahtarı ekle.")
    url=_base(pid,cfg)+route
    if pid=="custom":
        # Named providers have fixed official endpoints. Extra endpoints require
        # operator allowlisting; reject private addresses, credentials, redirects.
        try:
            ips=socket.getaddrinfo(urllib.parse.urlsplit(url).hostname,443,type=socket.SOCK_STREAM)
            if not ips or any(not ipaddress.ip_address(x[4][0]).is_global for x in ips): raise ProviderError("Özel API genel internet adresi olmalı.")
        except OSError: raise ProviderError("Özel API alan adı çözülemedi.") from None
    headers={"Content-Type":"application/json","Accept":"application/json"}
    if pid=="claude":
        headers.update({"x-api-key":cfg["key"],"anthropic-version":"2023-06-01"})
    else: headers["Authorization"]="Bearer "+cfg["key"]
    req=urllib.request.Request(url,data=json.dumps(payload).encode() if payload is not None else None,headers=headers)
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect).open(req,timeout=30) as response:
            raw=response.read(4_000_001)
            if len(raw)>4_000_000: raise ProviderError("API yanıtı çok büyük.")
            return json.loads(raw)
    except urllib.error.HTTPError as e:
        # Never return provider bodies/URLs/headers (may contain secrets).
        raise ProviderError(f"{CATALOG[pid][0]} HTTP {e.code}",e.code) from None
    except (urllib.error.URLError,TimeoutError,OSError,UnicodeError,json.JSONDecodeError):
        raise ProviderError(f"{CATALOG[pid][0]} bağlantı veya yanıt hatası.") from None

def valid_model(model):
    return isinstance(model,str) and bool(ID_RE.fullmatch(model))

def zero_model(row):
    if not str(row.get("id","")).endswith(":free"): return False
    p=row.get("pricing")
    if not isinstance(p,dict) or not {"prompt","completion"}<=p.keys(): return False
    try: return all(v is not None and Decimal(str(v))==0 for v in p.values())
    except (InvalidOperation,ValueError,TypeError): return False

def models(pid, refresh=False):
    cfg=config(pid)
    if not cfg.get("key"): raise ProviderError("Önce API anahtarı ekle.")
    with LOCK:
        cached=CACHE.get(pid)
        if cached and not refresh and time.monotonic()-cached[0]<300: return cached[1]
    data=_request(pid,cfg,"/models")
    items=data.get("data",[]) if isinstance(data,dict) else data
    if not isinstance(items,list): raise ProviderError("Model listesi desteklenmiyor; sağlayıcı belgelerini kontrol et.")
    rows=[{"id":r["id"],"pricing":r.get("pricing")} for r in items if isinstance(r,dict) and valid_model(r.get("id"))][:1500]
    with LOCK:
        if cfg!=config(pid): raise ProviderError("Bağlantı değişti; tekrar dene.")
        CACHE[pid]=(time.monotonic(),rows)
    return rows

def select_free(pid, model, confirmed=False):
    if not valid_model(model): raise ProviderError("Geçerli model kimliği gerekli.")
    cfg=config(pid)
    if not cfg.get("key"): raise ProviderError("Önce API anahtarı ekle.")
    if pid=="openrouter":
        if not any(r["id"]==model and zero_model(r) for r in models(pid)):
            raise ProviderError("Bu modelin sıfır fiyatlı :free sürümü doğrulanamadı.")
    elif pid not in ACCOUNT_FREE or confirmed is not True:
        raise ProviderError("Ücretsiz hesabı ve model kotasını sağlayıcıda doğrulamadan çağrı yapılamaz.")
    with LOCK:
        data=_read()
        if data.get(pid)!=cfg: raise ProviderError("Bağlantı değişti; tekrar dene.")
        data[pid]["free_model"]=model
        data[pid]["confirmed"]=pid!="openrouter" and confirmed is True
        _write(data)

def active(pid,model):
    if pid=="local": return True
    if pid not in CATALOG or not valid_model(model): return False
    cfg=config(pid)
    return bool(cfg.get("key") and model==cfg.get("free_model") and
                ((pid=="openrouter" and model.endswith(":free")) or (pid in ACCOUNT_FREE and cfg.get("confirmed"))))

def chat(pid, model, messages):
    if pid not in CATALOG or not valid_model(model): raise ProviderError("Model geçersiz.")
    cfg=config(pid)
    if not active(pid,model): raise ProviderError("Ücretsiz model etkin değil.")
    if pid=="openrouter":
        if not any(r["id"]==model and zero_model(r) for r in models(pid)):
            raise ProviderError("Sıfır fiyat doğrulanamadı; çağrı engellendi.")
    if pid=="claude":
        # Native adapter retained; policy currently prohibits paid Claude calls.
        payload={"model":model,"max_tokens":512,"system":"\n".join(m["content"] for m in messages if m["role"]=="system"),
                 "messages":[m for m in messages if m["role"]!="system"]}
        response=_request(pid,cfg,"/messages",payload)
        content="".join(x.get("text","") for x in response.get("content",[]) if x.get("type")=="text")
    else:
        payload={"model":model,"messages":messages,"max_tokens":512,"stream":False}
        if pid=="openrouter": payload["provider"]={"allow_fallbacks":False,"max_price":{"prompt":0,"completion":0}}
        response=_request(pid,cfg,"/chat/completions",payload)
        try: content=response["choices"][0]["message"]["content"]
        except (KeyError,IndexError,TypeError): raise ProviderError("Model metin yanıtı vermedi.") from None
    if not isinstance(content,str) or not content.strip(): raise ProviderError("Model boş yanıt verdi.")
    return content[:30000]

def init(c):
    c.execute("CREATE TABLE IF NOT EXISTS ai_assignments(agent_id INTEGER PRIMARY KEY, provider TEXT NOT NULL, model TEXT NOT NULL)")

def assign(c, aid, pid, model):
    row=c.execute("SELECT kind FROM agents WHERE id=?",(aid,)).fetchone()
    if not row or row["kind"] not in ("manager","code","coordination"): raise ProviderError("Bu ajan türü model ataması kullanmaz.")
    if pid=="local":
        c.execute("DELETE FROM ai_assignments WHERE agent_id=?",(aid,));return
    if not active(pid,model): raise ProviderError("Önce ücretsiz modeli etkinleştir.")
    c.execute("INSERT INTO ai_assignments VALUES(?,?,?) ON CONFLICT(agent_id) DO UPDATE SET provider=excluded.provider,model=excluded.model",(aid,pid,model))

def assignment(c,aid):
    row=c.execute("SELECT provider,model FROM ai_assignments WHERE agent_id=?",(aid,)).fetchone()
    return (row["provider"],row["model"]) if row else ("local","")
