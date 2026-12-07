import unittest, tempfile, threading, json, os, sqlite3
from pathlib import Path
from http.server import ThreadingHTTPServer
from urllib.request import build_opener, HTTPCookieProcessor, Request
from urllib.error import HTTPError
from http.cookiejar import CookieJar
import app
class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(); app.DB=Path(cls.tmp.name)/'test.db'
        os.environ['ADMIN_PASSWORD']='TestAdmin!12345'; app.init_db()
        cls.server=ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True); cls.thread.start()
        cls.base='http://127.0.0.1:'+str(cls.server.server_port)
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown(); cls.server.server_close(); cls.thread.join(); cls.tmp.cleanup()
    def call(self,client,path,data=None):
        req=Request(self.base+'/api/'+path,data=None if data is None else json.dumps(data).encode(),headers={'Content-Type':'application/json'})
        try:
            with client.open(req,timeout=5) as r: return r.status,json.load(r)
        except HTTPError as e: return e.code,json.load(e)
    def client(self): return build_opener(HTTPCookieProcessor(CookieJar()))
    def test_full_flow(self):
        a,v,w=self.client(),self.client(),self.client()
        def ck(client,path,event=None,code=200):
            actual,data=self.call(client,path,event); self.assertEqual(actual,code,(path,data)); return data
        camp={'titulo':'Mutirão','descricao':'Limpeza','inicio':'2026-12-01','fim':'2026-12-31'}
        ck(a,'campanhas',camp,401)
        ck(a,'login',{'email':'admin@example.org','senha':'errada'},401)
        ck(a,'login',{'email':'admin@example.org','senha':'TestAdmin!12345'})
        cid=ck(a,'campanhas',camp,201)['id']
        for cli,email in [(v,'v@example.org'),(w,'w@example.org')]:
            cred={'email':email,'senha':'Voluntario!123'}
            ck(cli,'cadastro',dict(cred,nome='Pessoa Teste'),201)
            ck(cli,'login',cred)
        ck(v,'campanhas',camp,403)
        ck(v,'relatorio',code=403)
        event={'campanha_id':cid,'titulo':'Limpeza','local':'Praça','data_hora':'2026-12-15T09:00','vagas':1}
        eid=ck(a,'eventos',event,201)['id']
        ck(a,'eventos',dict(event,vagas=0),400)
        ck(v,'inscricoes',{'evento_id':eid},201)
        ck(v,'inscricoes',{'evento_id':eid},409)
        ck(w,'inscricoes',{'evento_id':eid},409)
        mine=ck(v,'minhas-inscricoes')
        ck(w,'cancelar',{'inscricao_id':mine[0]['id']},404)
        ck(v,'cancelar',{'inscricao_id':mine[0]['id']})
        ck(w,'inscricoes',{'evento_id':eid},201)
        ck(a,'doacoes',{'campanha_id':cid,'tipo':'Alimentos','quantidade':5,'valor_centavos':2000},201)
        report=ck(a,'relatorio?campanha_id='+str(cid))
        self.assertEqual((report[0]['inscricoes'],report[0]['doacoes'],report[0]['valor_centavos']),(1,1,2000))
        self.assertEqual(ck(a,'indicadores')['eventos'],1)
        ck(a,'status',{'campanha_id':cid,'status':'encerrada'})
        ck(v,'inscricoes',{'evento_id':eid},409)
        ck(v,'logout',{})
        ck(v,'minhas-inscricoes',code=401)
        with sqlite3.connect(app.DB) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM campanhas').fetchone()[0],1)
            self.assertNotIn('Voluntario!123',db.execute("SELECT senha_hash FROM usuarios WHERE email='v@example.org'").fetchone()[0])
    def test_static(self):
        with self.client().open(self.base+'/') as r: self.assertIn(b'Conecta Comunidade',r.read())
    def test_responses(self):
        self.assertEqual(self.call(self.client(),'inexistente')[0],404)
        self.assertEqual(self.call(self.client(),'cadastro',{'nome':'X','email':'invalido','senha':'curta'})[0],400)
if __name__=='__main__': unittest.main()
