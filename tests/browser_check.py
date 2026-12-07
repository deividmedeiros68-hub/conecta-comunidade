"""Evidência visual: requer playwright e Chromium instalados."""
import os,tempfile,subprocess,time,sys
from pathlib import Path
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as temp:
    server=subprocess.Popen([sys.executable,str(root/'app.py')],env=dict(os.environ,DATABASE_PATH=temp+'/test.db',ADMIN_PASSWORD='TestAdmin!12345',PORT='8765'))
    try:
        time.sleep(1)
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH','/usr/bin/chromium'),args=['--no-sandbox'])
            page=browser.new_page(viewport={'width':1280,'height':1000})
            errors=[]; page.on('pageerror',lambda e: errors.append(str(e)))
            page.goto('http://127.0.0.1:8765/')
            def form(route,fields):
                f=page.locator('form[data-route="'+route+'"]')
                for k,v in fields.items():
                    el=f.locator('[name="'+k+'"]')
                    if el.evaluate('(e)=>e.tagName')=='SELECT': el.select_option(v)
                    else: el.fill(v)
                with page.expect_response(lambda r:r.url.endswith('/api/'+route) and r.request.method=='POST') as response: f.locator('button').click()
                assert response.value.ok, response.value.text()
            page.screenshot(path=str(root/'evidencias/01-acesso.png'),full_page=True)
            form('login',{'email':'admin@example.org','senha':'TestAdmin!12345'})
            page.locator('#admin').wait_for()
            form('campanhas',{'titulo':'Campanha de solidariedade','descricao':'Arrecadação de alimentos e apoio à comunidade.','inicio':'2026-12-01','fim':'2026-12-31'})
            page.get_by_text('Campanha de solidariedade',exact=True).first.wait_for()
            form('eventos',{'campanha_id':'1','titulo':'Mutirão comunitário','local':'Centro comunitário','data_hora':'2026-12-19T09:00','vagas':'10'})
            form('doacoes',{'campanha_id':'1','tipo':'Alimentos','quantidade':'20','valor_centavos':'15000'})
            page.wait_for_timeout(400)
            page.screenshot(path=str(root/'evidencias/02-admin.png'),full_page=True)
            page.locator('#logout').click(); page.locator('#auth').wait_for()
            form('cadastro',{'nome':'Voluntário fictício','email':'voluntario@example.org','senha':'Voluntario!123'})
            form('login',{'email':'voluntario@example.org','senha':'Voluntario!123'})
            page.get_by_role('button',name='Inscrever-se').click()
            page.get_by_text('confirmada',exact=False).first.wait_for()
            page.screenshot(path=str(root/'evidencias/03-inscricao.png'),full_page=True)
            page.set_viewport_size({'width':390,'height':844}); page.wait_for_timeout(200)
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            page.screenshot(path=str(root/'evidencias/04-mobile.png'),full_page=True)
            assert not errors,errors
            print('PASS: cadastro, login administrativo, campanha, evento, doação, inscrição, layout móvel sem rolagem horizontal e ausência de erros JavaScript.')
            browser.close()
    finally: server.terminate(); server.wait(timeout=5)
