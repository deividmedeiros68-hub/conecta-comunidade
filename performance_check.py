"""Local controlled load test; no external service or personal data."""
import sys, tempfile, threading, time, json, statistics
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.request import urlopen
from http.server import ThreadingHTTPServer
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app
class Quiet(app.Handler):
    def log_message(self,*args): pass
with tempfile.TemporaryDirectory() as tmp:
    app.DB=Path(tmp)/'load.db';app.init_db()
    server=ThreadingHTTPServer(('127.0.0.1',0),Quiet)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    base=f'http://127.0.0.1:{server.server_port}'
    def request(i):
        start=time.perf_counter()
        try:
            with urlopen(base+('/api/indicadores' if i%2 else '/api/campanhas'),timeout=10) as r:
                json.load(r); ok=r.status==200
        except Exception: ok=False
        return ok,(time.perf_counter()-start)*1000
    print('Teste de carga local; 200 consultas GET, 10 trabalhadores concorrentes, banco vazio.')
    start=time.perf_counter()
    try:
        with ThreadPoolExecutor(max_workers=10) as pool: results=list(pool.map(request,range(200)))
        elapsed=time.perf_counter()-start
        times=sorted(t for _,t in results); success=sum(ok for ok,_ in results)
        p95=times[189]
        print(f'Sucesso: {success}/200; falhas: {200-success}; duração: {elapsed:.3f}s; vazão: {200/elapsed:.1f} req/s')
        print(f'Latência média: {statistics.mean(times):.2f} ms; mediana: {statistics.median(times):.2f} ms; P95: {p95:.2f} ms; máxima: {max(times):.2f} ms')
        print('Critério exploratório: 100% HTTP 200 e P95 <= 2000 ms.')
        print('APROVADO' if success==200 and p95<=2000 else 'REPROVADO')
    finally: server.shutdown();server.server_close();thread.join()
