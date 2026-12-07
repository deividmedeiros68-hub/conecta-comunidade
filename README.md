# Conecta Comunidade — versão 2.0
Aplicação acadêmica de gestão de ações sociais e voluntariado.
## Instalação
Python 3.10+; sem dependências de execução. Extraia o ZIP em uma pasta nova (o esquema da versão anterior é incompatível).
No Linux/macOS:
```sh
export ADMIN_EMAIL=admin@example.org
read -s ADMIN_PASSWORD; export ADMIN_PASSWORD
python3 app.py
```
No PowerShell: defina `$env:ADMIN_EMAIL = "admin@example.org"` e `$env:ADMIN_PASSWORD` com senha privada de pelo menos 12 caracteres; execute `py app.py`.
Acesse http://127.0.0.1:8000. O administrador é criado apenas na inicialização; mudar a variável não altera sua senha existente. Voluntários criam a própria conta.
## Funcionalidades
Cadastre campanhas, eventos e doações pelo perfil administrativo; encerre/reabra campanhas e filtre relatórios. Voluntários podem cadastrar-se, autenticar, inscrever-se e cancelar inscrições. Consulte indicadores na página inicial. Não há processamento financeiro.
## Estrutura
- app.py: servidor HTTP, API JSON, validações, sessões e SQLite.
- static/: interface HTML, CSS e JavaScript.
- tests/test_api.py: testes automatizados.
- tests/browser_check.py: roteiro automatizado opcional com Playwright e Chromium.
- evidencias/: saídas reais de testes.
## Testes
`python -m unittest discover -s tests -v`. O banco temporário dos testes não altera dados locais.
Para a interface: instale Playwright e Chromium em ambiente próprio e execute `python tests/browser_check.py` (defina CHROMIUM_PATH se necessário). O roteiro gera capturas de tela. Na execução atual o navegador estava indisponível.
## Manutenção
Pare o servidor antes de copiar conecta.db para backup; restaure em pasta separada e execute testes. Não versione a base ou credenciais. Revise logs de console, trate problemas em branch, teste e registre alterações antes de nova versão. Use banco novo na versão 2; não há migração automática do esquema anterior.
## Publicação
O servidor roda localmente por padrão. Para demonstração remota, configure um serviço Python com comando `python app.py`, HOST=0.0.0.0, PORT fornecida pelo serviço, ADMIN_EMAIL, ADMIN_PASSWORD e DATABASE_PATH apontando para volume persistente. Utilize proxy HTTPS e SECURE_COOKIE=1. Provedor deve oferecer limitação de requisições e proteção contra abuso; não use dados pessoais reais nesta versão. O servidor padrão Python não é adequado a produção. Não há URL pública validada.
## GitHub
Repositório informado no documento original: https://github.com/deividmedeiros68-hub/conecta-comunidade.git. Este pacote contém uma versão atualizada local; não houve envio autorizado dessa versão ao repositório.
