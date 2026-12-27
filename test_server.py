import base64, json, tempfile, threading, time, unittest, urllib.request, urllib.error, urllib.parse
from pathlib import Path
from unittest.mock import patch
import server

class TestApp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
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
