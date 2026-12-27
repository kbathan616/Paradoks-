import base64, json, tempfile, threading, time, unittest, urllib.request, urllib.error, urllib.parse
from pathlib import Path
from unittest.mock import patch
import server
import providers

class TestApp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.vault_patch=patch.dict("os.environ",{"PARADOKS_PROVIDER_VAULT":str(Path(cls.tmp.name)/"providers.json")})
        cls.vault_patch.start()
        providers.CACHE.clear()
        server.DB=Path(cls.tmp.name)/"test.db"
        server.PASSWORD="test-password-only"
        server.MODEL=""
        server.init()
        cls.http=server.ThreadingHTTPServer(("127.0.0.1",0),server.Handler)
        cls.base="http://127.0.0.1:"+str(cls.http.server_port)
        threading.Thread(target=cls.http.serve_forever,daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.http.server_close()
        cls.vault_patch.stop()
        providers.CACHE.clear()
        cls.tmp.cleanup()

    def request(self,path,data=None,auth=True,headers=None):
        h={"Content-Type":"application/json"}
        if auth: h["Authorization"]="Basic "+base64.b64encode(b"admin:test-password-only").decode()
        h.update(headers or {})
        req=urllib.request.Request(self.base+path,data=None if data is None else json.dumps(data).encode(),headers=h)
        with urllib.request.urlopen(req,timeout=3) as r:
            raw=r.read()
            return json.loads(raw) if r.headers.get_content_type()=="application/json" else raw

    def test_auth(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx: self.request("/api/state",auth=False)
        self.assertEqual(ctx.exception.code,401)

    def test_ui(self):
        self.assertIn(b"PARADOKS",self.request("/"))

    def test_form_login(self):
        self.assertIn(b'action="/login"', self.request("/",auth=False))
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self,*args,**kwargs): return None
        opener=urllib.request.build_opener(NoRedirect)
        def login(password):
            req=urllib.request.Request(self.base+"/login",data=urllib.parse.urlencode({"username":"admin","password":password}).encode(),headers={"Content-Type":"application/x-www-form-urlencoded"})
            return opener.open(req,timeout=3)
        with self.assertRaises(urllib.error.HTTPError) as bad:
            login("wrong")
        self.assertEqual(bad.exception.code,401)
        self.assertIsNone(bad.exception.headers.get("WWW-Authenticate"))
        with self.assertRaises(urllib.error.HTTPError) as good:
            login(server.PASSWORD)
        self.assertEqual(good.exception.code,303)
        raw=good.exception.headers["Set-Cookie"]
        self.assertIn("HttpOnly",raw)
        self.assertIn("Secure",raw)
        cookie=raw.split(";",1)[0]
        self.assertIn("agents",self.request("/api/state",auth=False,headers={"Cookie":cookie}))
        with self.assertRaises(urllib.error.HTTPError):
            self.request("/api/state",auth=False,headers={"Cookie":cookie+"x"})

    def test_agents_and_tasks(self):
        state=self.request("/api/state")
        self.assertEqual(len(state["agents"]),6)
        self.request("/api/agents",{"name":"Test","kind":"terminal","description":"diagnostic"})
        agent=next(x for x in self.request("/api/state")["agents"] if x["name"]=="Test")
        self.request("/api/agents",{"id":agent["id"],"name":"Updated","kind":"terminal","description":"test"})
        self.request("/api/tasks",{"agent":agent["id"],"prompt":"Ortam bilgisi"})
        for _ in range(50):
            t=self.request("/api/state")["tasks"][0]
            if t["status"]!="running": break
            time.sleep(.03)
        self.assertEqual(t["status"],"done")
        self.assertEqual(t["agent"],"Updated")
        self.assertIn("SQLite",t["result"])
        self.request("/api/agents/delete",{"id":agent["id"]})
        self.assertEqual(len(self.request("/api/state")["agents"]),6)

    def test_manager_flow(self):
        state=self.request("/api/state")
        mgr=next(a for a in state["agents"] if a["kind"]=="manager")
        self.request("/api/manager/note",{"note":"Kalıcı not"})
        self.request("/api/manager/tool",{"kind":"text"})
        self.request("/api/tasks",{"agent":mgr["id"],"prompt":"/ajan Metin ajanı | text | test"})
        for _ in range(100):
            t=self.request("/api/state")["tasks"][0]
            if t["status"]!="running": break
            time.sleep(.03)
        self.assertEqual(t["status"],"done")
        self.request("/api/tasks",{"agent":mgr["id"],"prompt":"/gorev text | bir iki"})
        for _ in range(100):
            state=self.request("/api/state")
            if not any(x["status"]=="running" for x in state["tasks"]): break
            time.sleep(.03)
        self.assertTrue(any("Kelime: 2" in t["result"] for t in state["tasks"]))
        self.assertTrue(any(x["content"]=="Kalıcı not" for x in state["manager"]["memory"]))
        self.request("/api/manager/rollback",{"id":state["manager"]["changes"][0]["id"]})
        state=self.request("/api/state")
        self.assertFalse(any(a["name"]=="Metin ajanı" for a in state["agents"]))
        self.request("/api/manager/rollback",{"id":state["manager"]["changes"][1]["id"]})
        self.assertFalse(next(t for t in self.request("/api/state")["manager"]["tools"] if t["kind"]=="text")["active"])

    def test_manager_chat(self):
        import manager
        with patch.object(server,"execute",return_value="Merhaba!"):
            self.assertEqual(manager.run(server.db,server.execute,"test",server.ROOT,"Merhaba"),"Merhaba!")
        self.assertIn("Merhaba!",self.request("/api/state")["manager"]["memory"][0]["content"])

    def test_manager_reject_untrusted_tool(self):
        with self.assertRaises(urllib.error.HTTPError):
            self.request("/api/manager/tool",{"kind":"arbitrary-shell"})

    def test_provider_secret_and_paid_lock(self):
        secret="test-key-not-real"
        self.request("/api/providers/save",{"provider":"openai","key":secret})
        state=self.request("/api/state")
        self.assertEqual(len(state["providers"]),16)
        self.assertNotIn(secret,json.dumps(state))
        self.assertEqual(providers.vault_path().stat().st_mode & 0o777,0o600)
        with patch.object(providers,"_request") as remote:
            with self.assertRaises(urllib.error.HTTPError):
                self.request("/api/providers/free",{"provider":"openai","model":"gpt-test","confirmed":True})
            with self.assertRaises(providers.ProviderError):
                providers.chat("openai","gpt-test",[])
            remote.assert_not_called()
        self.request("/api/providers/remove",{"provider":"openai"})

    def test_provider_free_catalog_assignment(self):
        self.request("/api/providers/save",{"provider":"openrouter","key":"test-key"})
        entries={"data":[{"id":"vendor/test:free","pricing":{"prompt":"0","completion":"0","request":"0"}},{"id":"vendor/paid:free","pricing":{"prompt":"0.01","completion":"0"}},{"id":"vendor/paid"}]}
        def remote(pid,cfg,route,payload=None):
            if route=="/models": return entries
            self.assertEqual(payload["model"],"vendor/test:free")
            self.assertEqual(payload["provider"]["max_price"],{"prompt":0,"completion":0})
            self.assertEqual(payload["max_tokens"],512)
            return {"choices":[{"message":{"content":"Mock ücretsiz yanıt"}}]}
        with patch.object(providers,"_request",side_effect=remote):
            models=self.request("/api/providers/models",{"provider":"openrouter"})["models"]
            self.assertEqual([m["id"] for m in models if m["free"]],["vendor/test:free"])
            with self.assertRaises(urllib.error.HTTPError):
                self.request("/api/providers/free",{"provider":"openrouter","model":"vendor/paid:free"})
            self.request("/api/providers/free",{"provider":"openrouter","model":"vendor/test:free"})
            aid=next(a["id"] for a in self.request("/api/state")["agents"] if a["kind"]=="code")
            self.request("/api/providers/assign",{"agent":aid,"provider":"openrouter","model":"vendor/test:free"})
            self.request("/api/tasks",{"agent":aid,"prompt":"Merhaba"})
            for _ in range(100):
                t=self.request("/api/state")["tasks"][0]
                if t["status"]!="running": break
                time.sleep(.03)
            self.assertEqual(t["status"],"done")
            self.assertIn("Mock ücretsiz yanıt",t["result"])
        self.request("/api/providers/remove",{"provider":"openrouter"})
        self.assertFalse(self.request("/api/state")["assignments"])

    def test_provider_quota_fallback(self):
        with patch.object(providers,"chat",side_effect=providers.ProviderError("quota",429)),patch.object(server,"MODEL","local-test"),patch.object(server,"json_request",return_value={"message":{"content":"Yerel yanıt"}}) as local:
            result=server.execute("code","test",selection=("openrouter","test:free"))
            self.assertIn("Yerel yanıt",result);local.assert_called_once()
        with patch.object(providers,"chat",side_effect=providers.ProviderError("paid lock")),patch.object(server,"json_request") as local:
            with self.assertRaises(providers.ProviderError):server.execute("code","test",selection=("openrouter","test:free"))
            local.assert_not_called()

    def test_provider_account_confirmation_and_custom(self):
        self.request("/api/providers/save",{"provider":"groq","key":"test-key"})
        with self.assertRaises(urllib.error.HTTPError):
            self.request("/api/providers/free",{"provider":"groq","model":"test","confirmed":False})
        self.request("/api/providers/free",{"provider":"groq","model":"test","confirmed":True})
        self.request("/api/providers/remove",{"provider":"groq"})
        with patch.dict("os.environ",{"PARADOKS_CUSTOM_API_HOSTS":"api.example.com"}):
            with self.assertRaises(providers.ProviderError): providers.save("custom","test-key","http://api.example.com/v1")
            with self.assertRaises(providers.ProviderError): providers.save("custom","test-key","https://127.0.0.1/v1")
            with self.assertRaises(providers.ProviderError): providers.save("custom","test-key","https://api.example.com@evil.example/v1")
            providers.save("custom","test-key","https://api.example.com/v1")
            providers.remove("custom")

    def test_provider_invalid_auth(self):
        with self.assertRaises(urllib.error.HTTPError) as e:
            self.request("/api/providers/save",{"provider":"groq","key":"test-key"},auth=False)
        self.assertEqual(e.exception.code,401)

    def test_cross_site(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.request("/api/agents",{"name":"x","kind":"terminal"},headers={"Sec-Fetch-Site":"cross-site"})
        self.assertEqual(ctx.exception.code,403)

    def test_browser_scope(self):
        with self.assertRaises(ValueError): server.execute("browser","http://127.0.0.1/")
        with self.assertRaises(ValueError): server.execute("browser","https://tr.wikipedia.org@evil.com/wiki/X")

    def test_browser_mock(self):
        with patch.object(server,"wiki",return_value={"query":{"pages":[{"title":"Test","extract":"İçerik"}]}}):
            self.assertIn("İçerik",server.execute("browser","https://tr.wikipedia.org/wiki/Test"))

    def test_research_mock(self):
        with patch.object(server,"wiki",return_value={"query":{"search":[{"title":"Example","pageid":123}]}}):
            self.assertIn("curid=123",server.execute("research","example"))

    def test_model_disconnected(self):
        with self.assertRaises(ValueError): server.execute("code","test")
        self.assertIn("1.",server.execute("coordination","test"))

if __name__=="__main__": unittest.main()
