"""Conecta Comunidade — aplicação acadêmica integrada."""
import os, json, sqlite3, secrets, hashlib, hmac, re
from datetime import date, datetime
from pathlib import Path
from contextlib import contextmanager
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
from http.cookies import SimpleCookie
ROOT=Path(__file__).resolve().parent
DB=Path(os.getenv('DATABASE_PATH', str(ROOT/'conecta.db')))

@contextmanager
def connect():
    c=sqlite3.connect(DB, timeout=10)
    c.row_factory=sqlite3.Row
    c.execute('PRAGMA foreign_keys=ON')
    try:
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()

def password_hash(password, salt=None):
    salt=salt or secrets.token_hex(16)
    return salt+':'+hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),600000).hex()

def init_db():
    with connect() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS usuarios(id INTEGER PRIMARY KEY,nome TEXT NOT NULL,email TEXT UNIQUE NOT NULL,senha_hash TEXT NOT NULL,perfil TEXT NOT NULL CHECK(perfil IN ('admin','voluntario')));
        CREATE TABLE IF NOT EXISTS campanhas(id INTEGER PRIMARY KEY,titulo TEXT NOT NULL,descricao TEXT NOT NULL,inicio TEXT NOT NULL,fim TEXT NOT NULL,status TEXT NOT NULL CHECK(status IN ('ativa','encerrada')),responsavel_id INTEGER NOT NULL REFERENCES usuarios(id));
        CREATE TABLE IF NOT EXISTS eventos(id INTEGER PRIMARY KEY,campanha_id INTEGER NOT NULL REFERENCES campanhas(id),titulo TEXT NOT NULL,data_hora TEXT NOT NULL,local TEXT NOT NULL,vagas INTEGER NOT NULL CHECK(vagas>0));
        CREATE TABLE IF NOT EXISTS inscricoes(id INTEGER PRIMARY KEY,usuario_id INTEGER NOT NULL REFERENCES usuarios(id),evento_id INTEGER NOT NULL REFERENCES eventos(id),status TEXT NOT NULL DEFAULT 'confirmada',UNIQUE(usuario_id,evento_id));
        CREATE TABLE IF NOT EXISTS doacoes(id INTEGER PRIMARY KEY,campanha_id INTEGER NOT NULL REFERENCES campanhas(id),tipo TEXT NOT NULL,quantidade INTEGER NOT NULL CHECK(quantidade>0),valor_centavos INTEGER NOT NULL CHECK(valor_centavos>=0),registrada_em TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS sessoes(token TEXT PRIMARY KEY,usuario_id INTEGER REFERENCES usuarios(id),expira TEXT NOT NULL);
        """)
        pw=os.getenv('ADMIN_PASSWORD')
        if pw:
            if len(pw)<12: raise ValueError('ADMIN_PASSWORD deve ter pelo menos 12 caracteres')
            c.execute("INSERT OR IGNORE INTO usuarios(nome,email,senha_hash,perfil) VALUES(?,?,?,'admin')",('Administrador',os.getenv('ADMIN_EMAIL','admin@example.org').lower(),password_hash(pw)))

class ApiError(Exception):
    def __init__(self,status,msg): self.status=status; self.msg=msg

def required(d,k,maxlen=200):
    v=d.get(k)
    if not isinstance(v,str) or not v.strip() or len(v)>maxlen: raise ApiError(400,'Campo inválido: '+k)
    return v.strip()

def integer(d,k,minimum=1):
    v=d.get(k)
    if isinstance(v,bool) or not str(v).isdigit() or not minimum<=int(v)<=100000000: raise ApiError(400,'Campo inválido: '+k)
    return int(v)

class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*a,**kw): super().__init__(*a,directory=str(ROOT/'static'),**kw)
    def end_headers(self):
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; frame-ancestors 'none'")
        super().end_headers()
    def respond(self,status,data,cookie=None):
        b=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(status); self.send_header('Content-Type','application/json; charset=utf-8'); self.send_header('Content-Length',str(len(b))); self.send_header('Cache-Control','no-store')
        if cookie: self.send_header('Set-Cookie',cookie)
        self.end_headers(); self.wfile.write(b)
    def token(self):
        cookie=SimpleCookie(self.headers.get('Cookie',''))
        return cookie['sessao'].value if 'sessao' in cookie else ''
    def user(self,c):
        return c.execute("SELECT u.id,u.nome,u.perfil FROM sessoes s JOIN usuarios u ON u.id=s.usuario_id WHERE s.token=? AND s.expira>CURRENT_TIMESTAMP",(self.token(),)).fetchone()
    def require(self,c,admin=False):
        u=self.user(c)
        if not u: raise ApiError(401,'Faça login')
        if admin and u['perfil']!='admin': raise ApiError(403,'Acesso administrativo necessário')
        return u
    def do_GET(self):
        if not self.path.startswith('/api/'): return super().do_GET()
        self.dispatch(False)
    def do_POST(self): self.dispatch(True)
    def dispatch(self,post):
        try:
            path=urlparse(self.path).path
            d={}
            if post:
                if self.headers.get_content_type()!='application/json': raise ApiError(415,'Use JSON')
                n=int(self.headers.get('Content-Length','0'))
                if not 0<n<=20000: raise ApiError(400,'Tamanho inválido')
                d=json.loads(self.rfile.read(n))
                if not isinstance(d,dict): raise ApiError(400,'JSON inválido')
            with connect() as c:
                if post: c.execute('BEGIN IMMEDIATE')
                result,status,cookie=self.route(c,path,post,d)
            self.respond(status,result,cookie)
        except ApiError as e: self.respond(e.status,{'erro':e.msg})
        except (ValueError,TypeError,KeyError): self.respond(400,{'erro':'Dados inválidos'})
        except sqlite3.IntegrityError: self.respond(409,{'erro':'Registro duplicado ou vínculo inválido'})
        except sqlite3.Error: self.respond(503,{'erro':'Banco indisponível'})
    def route(self,c,p,post,d):
        def ok(x): return x,200,None
        def created(cur): return {'id':cur.lastrowid},201,None
        def rows(q,args=()): return [dict(r) for r in c.execute(q,args)]
        def cookie(t): return 'sessao='+t+'; Path=/; HttpOnly; SameSite=Strict'+('; Secure' if os.getenv('SECURE_COOKIE')=='1' else '')
        if not post:
            if p=='/api/eu':
                u=self.user(c); return ok(dict(u) if u else None)
            if p=='/api/campanhas': return ok(rows('SELECT id,titulo,descricao,inicio,fim,status FROM campanhas ORDER BY id DESC'))
            if p=='/api/eventos': return ok(rows("SELECT e.*,c.titulo campanha,c.status campanha_status,(SELECT COUNT(*) FROM inscricoes i WHERE i.evento_id=e.id AND i.status='confirmada') inscritos FROM eventos e JOIN campanhas c ON c.id=e.campanha_id ORDER BY e.data_hora"))
            if p=='/api/indicadores': return ok({t:c.execute('SELECT COUNT(*) FROM '+t).fetchone()[0] for t in ('campanhas','eventos','inscricoes','doacoes')})
            if p=='/api/minhas-inscricoes':
                u=self.require(c); return ok(rows('SELECT i.id,i.status,e.titulo FROM inscricoes i JOIN eventos e ON e.id=i.evento_id WHERE usuario_id=?',(u['id'],)))
            if p=='/api/relatorio':
                self.require(c,True)
                q=parse_qs(urlparse(self.path).query).get('campanha_id',[''])[0]
                return ok(rows("SELECT c.id,c.titulo,c.status,(SELECT COUNT(*) FROM eventos e WHERE e.campanha_id=c.id) eventos,(SELECT COUNT(*) FROM inscricoes i JOIN eventos e ON e.id=i.evento_id WHERE e.campanha_id=c.id AND i.status='confirmada') inscricoes,(SELECT COUNT(*) FROM doacoes d WHERE d.campanha_id=c.id) doacoes,(SELECT COALESCE(SUM(valor_centavos),0) FROM doacoes d WHERE d.campanha_id=c.id) valor_centavos FROM campanhas c WHERE (?='' OR c.id=?)",(q,q)))
        else:
            if p=='/api/cadastro':
                nome=required(d,'nome'); email=required(d,'email').lower(); pw=required(d,'senha',128)
                if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',email) or len(pw)<12: raise ApiError(400,'Informe e-mail válido e senha de pelo menos 12 caracteres')
                return created(c.execute("INSERT INTO usuarios(nome,email,senha_hash,perfil) VALUES(?,?,?,'voluntario')",(nome,email,password_hash(pw))))
            if p=='/api/login':
                email=required(d,'email').lower(); pw=required(d,'senha',128)
                u=c.execute('SELECT * FROM usuarios WHERE email=?',(email,)).fetchone()
                stored=u['senha_hash'] if u else '0'*32+':'+'0'*64
                if not hmac.compare_digest(password_hash(pw,stored.split(':')[0]),stored) or not u: raise ApiError(401,'Credenciais inválidas')
                c.execute('DELETE FROM sessoes WHERE expira<=CURRENT_TIMESTAMP OR token=?',(self.token(),))
                t=secrets.token_urlsafe(32); c.execute("INSERT INTO sessoes VALUES(?,?,datetime('now','+8 hours'))",(t,u['id']))
                return {'mensagem':'Login realizado'},200,cookie(t)
            if p=='/api/logout':
                c.execute('DELETE FROM sessoes WHERE token=?',(self.token(),)); return {},200,cookie('')+'; Max-Age=0'
            u=self.require(c,p in ('/api/campanhas','/api/status','/api/eventos','/api/doacoes'))
            if p=='/api/campanhas':
                titulo=required(d,'titulo',100); desc=required(d,'descricao',2000); inicio=date.fromisoformat(required(d,'inicio')); fim=date.fromisoformat(required(d,'fim'))
                if fim<inicio: raise ApiError(400,'Fim anterior ao início')
                return created(c.execute("INSERT INTO campanhas(titulo,descricao,inicio,fim,status,responsavel_id) VALUES(?,?,?,?,'ativa',?)",(titulo,desc,str(inicio),str(fim),u['id'])))
            if p=='/api/status':
                status=required(d,'status')
                if status not in ('ativa','encerrada'): raise ApiError(400,'Status inválido')
                cur=c.execute('UPDATE campanhas SET status=? WHERE id=?',(status,integer(d,'campanha_id')))
                if not cur.rowcount: raise ApiError(404,'Campanha inexistente')
                return ok({})
            if p=='/api/eventos':
                cid=integer(d,'campanha_id'); t=required(d,'titulo'); local=required(d,'local'); dt=datetime.fromisoformat(required(d,'data_hora')); vagas=integer(d,'vagas')
                camp=c.execute('SELECT * FROM campanhas WHERE id=?',(cid,)).fetchone()
                if not camp or camp['status']!='ativa' or not camp['inicio']<=dt.date().isoformat()<=camp['fim']: raise ApiError(400,'Evento fora da campanha ativa ou do período')
                return created(c.execute('INSERT INTO eventos(campanha_id,titulo,data_hora,local,vagas) VALUES(?,?,?,?,?)',(cid,t,dt.isoformat(),local,vagas)))
            if p=='/api/inscricoes':
                if u['perfil']!='voluntario': raise ApiError(403,'Somente voluntários podem se inscrever')
                eid=integer(d,'evento_id')
                event=c.execute('SELECT e.vagas,c.status FROM eventos e JOIN campanhas c ON c.id=e.campanha_id WHERE e.id=?',(eid,)).fetchone()
                if not event: raise ApiError(404,'Evento inexistente')
                if event['status']!='ativa': raise ApiError(409,'Campanha encerrada')
                old=c.execute('SELECT * FROM inscricoes WHERE evento_id=? AND usuario_id=?',(eid,u['id'])).fetchone()
                if old and old['status']=='confirmada': raise ApiError(409,'Inscrição duplicada')
                if c.execute("SELECT COUNT(*) FROM inscricoes WHERE evento_id=? AND status='confirmada'",(eid,)).fetchone()[0]>=event['vagas']: raise ApiError(409,'Vagas esgotadas')
                if old:
                    c.execute("UPDATE inscricoes SET status='confirmada' WHERE id=?",(old['id'],)); return ok({})
                return created(c.execute('INSERT INTO inscricoes(usuario_id,evento_id) VALUES(?,?)',(u['id'],eid)))
            if p=='/api/cancelar':
                cur=c.execute("UPDATE inscricoes SET status='cancelada' WHERE id=? AND usuario_id=?",(integer(d,'inscricao_id'),u['id']))
                if not cur.rowcount: raise ApiError(404,'Inscrição inexistente')
                return ok({})
            if p=='/api/doacoes':
                return created(c.execute('INSERT INTO doacoes(campanha_id,tipo,quantidade,valor_centavos) VALUES(?,?,?,?)',(integer(d,'campanha_id'),required(d,'tipo'),integer(d,'quantidade'),integer(d,'valor_centavos',0))))
        raise ApiError(404,'Recurso não encontrado')

if __name__=='__main__':
    init_db()
    port=int(os.getenv('PORT','8000')); host=os.getenv('HOST','127.0.0.1')
    print(f'Conecta Comunidade em http://{host}:{port}',flush=True)
    ThreadingHTTPServer((host,port),Handler).serve_forever()
