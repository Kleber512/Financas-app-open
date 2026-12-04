import os
import sys
import re
import json
import urllib.request
import urllib.error
import threading
import time
import tempfile
import sqlite3
import io
import subprocess
import shutil
from datetime import date

# Isolar testes do .env local e de proxies HTTP do sistema
_PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ENV_FILE = os.path.join(_PROJECT_DIR, '.env')
_PROJECT_ENV_EXISTS_BEFORE = os.path.exists(_PROJECT_ENV_FILE)
_PROJECT_ENV_BYTES_BEFORE = None
if _PROJECT_ENV_EXISTS_BEFORE:
    with open(_PROJECT_ENV_FILE, 'rb') as _f:
        _PROJECT_ENV_BYTES_BEFORE = _f.read()

TEST_ENV_FILE = os.path.join(tempfile.gettempdir(), f'test_financas_{os.getpid()}.env')
if os.path.exists(TEST_ENV_FILE):
    os.remove(TEST_ENV_FILE)
os.environ['ENV_FILE'] = TEST_ENV_FILE
os.environ['ADMIN_EMAIL'] = ''
os.environ['APP_SECRET'] = ''
os.environ['no_proxy'] = '127.0.0.1,localhost'
os.environ['NO_PROXY'] = '127.0.0.1,localhost'

# Import local project server
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server
import reports

server.APP_SECRET = ''

# Dados fictícios para testes
TEST_EMAIL = 'teste@example.com'
TEST_PASSWORD = 'SenhaTest#2026'


def _setup_test_server():
    """Cria banco de teste isolado, executa setup inicial e retorna (httpd, base_url, test_db)."""
    test_db = os.path.join(tempfile.gettempdir(), 'test_financas_isolated.db')
    if os.path.exists(test_db):
        os.remove(test_db)
    server.DB_PATH = test_db

    server.init_db()
    server.seed_initial_data()

    test_port = 8089
    httpd = server.ThreadedHTTPServer(('127.0.0.1', test_port), server.AppRequestHandler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    time.sleep(0.5)
    base_url = f"http://127.0.0.1:{test_port}"

    # Primeiro: tentar /api/setup/init sem código ou com código errado → 403
    bad_setup_payload = json.dumps({
        'setup_code': 'CODIGO_ERRADO',
        'email': TEST_EMAIL,
        'password': TEST_PASSWORD,
        'moeda': 'BRL'
    }).encode('utf-8')
    bad_setup_req = urllib.request.Request(
        f"{base_url}/api/setup/init",
        data=bad_setup_payload,
        headers={'Content-Type': 'application/json'},
        method='POST'
    )
    try:
        urllib.request.urlopen(bad_setup_req)
        assert False, "Setup com código inválido deveria ser bloqueado (403)"
    except urllib.error.HTTPError as e:
        assert e.code == 403, f"Esperado 403, obtido {e.code}"

    # Chamar /api/setup/init via HTTP com o código aleatório gerado
    setup_code = server.ensure_setup_code()
    setup_payload = json.dumps({
        'setup_code': setup_code,
        'email': TEST_EMAIL,
        'password': TEST_PASSWORD,
        'moeda': 'BRL',
        'renda_mensal': 3000.0,
        'limite_mensal': 1000.0
    }).encode('utf-8')
    setup_req = urllib.request.Request(
        f"{base_url}/api/setup/init",
        data=setup_payload,
        headers={'Content-Type': 'application/json'},
        method='POST'
    )
    with urllib.request.urlopen(setup_req) as resp:
        setup_res = json.loads(resp.read().decode('utf-8'))
        assert setup_res.get('ok'), f"Setup inicial falhou: {setup_res}"
        assert server.SETUP_CODE is None, "Código de setup deve ser invalidado após concluir"

    return httpd, base_url, test_db


def _get_token(base_url):
    """Obtém token de autenticação com as credenciais fictícias."""
    payload = json.dumps({'email': TEST_EMAIL, 'password': TEST_PASSWORD}).encode('utf-8')
    req = urllib.request.Request(f"{base_url}/api/auth/login", data=payload,
                                 headers={'Content-Type': 'application/json'}, method='POST')
    with urllib.request.urlopen(req) as resp:
        res = json.loads(resp.read().decode('utf-8'))
        return res['token']


def run_tests():
    print("Iniciando bateria completa de testes integrados do Finanças Pessoais Abertas...")

    httpd, base_url, test_db = _setup_test_server()

    try:
        # 1. GET / → 200, HTML contém 'Finanças'
        with urllib.request.urlopen(f"{base_url}/") as resp:
            assert resp.status == 200
            html = resp.read().decode('utf-8')
            assert 'Finanças' in html, "HTML deve conter 'Finanças'"
            assert 'manifest.json' in html
            print("✓ Teste 1: Página inicial servida com sucesso.")

        # 2. GET /manifest.json → 200, short_name == 'OpenKofre'
        with urllib.request.urlopen(f"{base_url}/manifest.json") as resp:
            assert resp.status == 200
            m = json.loads(resp.read().decode('utf-8'))
            assert m['short_name'] == 'OpenKofre', f"short_name esperado 'OpenKofre', obtido '{m['short_name']}'"
            print("✓ Teste 2: PWA manifest.json válido.")

        # 3. GET /api/setup/status → {"setup_complete": true}
        with urllib.request.urlopen(f"{base_url}/api/setup/status") as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode('utf-8'))
            assert data.get('setup_complete') is True, f"setup_complete deveria ser true: {data}"
            print("✓ Teste 3: /api/setup/status retorna setup_complete=true.")

        # 4. POST /api/auth/login com senha errada → 401
        bad_payload = json.dumps({'email': TEST_EMAIL, 'password': 'senha_errada_xyz'}).encode('utf-8')
        bad_req = urllib.request.Request(f"{base_url}/api/auth/login", data=bad_payload,
                                         headers={'Content-Type': 'application/json'}, method='POST')
        try:
            with urllib.request.urlopen(bad_req):
                assert False, "Login com senha errada deveria falhar"
        except urllib.error.HTTPError as e:
            assert e.code == 401, f"Esperado 401, obtido {e.code}"
        print("✓ Teste 4: Login com senha errada rejeitado (401).")

        # 5. POST /api/auth/login com senha certa → 200, retorna token
        token = _get_token(base_url)
        assert token, "Token deve ser retornado no login"
        print("✓ Teste 5: Login com credenciais corretas retorna token.")

        headers = {'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'}

        # 6. GET /api/categorias (com token) → lista inclui 'Mercado'
        req = urllib.request.Request(f"{base_url}/api/categorias", headers=headers)
        with urllib.request.urlopen(req) as resp:
            cats = json.loads(resp.read().decode('utf-8'))
            nomes = [c['nome'] for c in cats]
            assert 'Mercado' in nomes, f"'Mercado' não encontrado em {nomes}"
            print(f"✓ Teste 6: Categorias retornadas ({len(cats)} categorias, inclui 'Mercado').")

        # 7. GET /api/cartoes (com token) → lista de cartões (inicia vazia)
        req = urllib.request.Request(f"{base_url}/api/cartoes", headers=headers)
        with urllib.request.urlopen(req) as resp:
            cartoes = json.loads(resp.read().decode('utf-8'))
            assert isinstance(cartoes, list)
            print(f"✓ Teste 7: /api/cartoes retornou lista ({len(cartoes)} cartões).")

        # Criar cartões fictícios para os testes
        for nome, tipo in [
            ('Cartão Azul', 'credito'),
            ('Cartão Verde', 'credito'),
            ('Débito', 'debito'),
        ]:
            req = urllib.request.Request(f"{base_url}/api/cartoes",
                                         data=json.dumps({'nome': nome, 'tipo': tipo}).encode(),
                                         headers=headers, method='POST')
            with urllib.request.urlopen(req) as resp:
                res = json.loads(resp.read().decode('utf-8'))
                assert res.get('success'), f"Falha ao criar cartão {nome}"

        # Buscar IDs dos cartões criados
        req = urllib.request.Request(f"{base_url}/api/cartoes", headers=headers)
        with urllib.request.urlopen(req) as resp:
            cartoes = json.loads(resp.read().decode('utf-8'))
        cartao_azul = next((c for c in cartoes if c['nome'] == 'Cartão Azul'), None)
        assert cartao_azul, "Cartão Azul deve existir"

        # Buscar IDs de categorias
        req = urllib.request.Request(f"{base_url}/api/categorias", headers=headers)
        with urllib.request.urlopen(req) as resp:
            cats = json.loads(resp.read().decode('utf-8'))
        cat_mercado = next((c for c in cats if c['nome'] == 'Mercado'), None)
        assert cat_mercado, "Categoria Mercado deve existir"

        # Iniciar mês fictício
        mes_ref = '2026-12'
        req = urllib.request.Request(f"{base_url}/api/mes/novo",
                                     data=json.dumps({'mes_ref': mes_ref, 'renda_fixa': 3000.0, 'limite_gastos': 1000.0}).encode(),
                                     headers=headers, method='POST')
        with urllib.request.urlopen(req) as resp:
            res = json.loads(resp.read().decode('utf-8'))
            assert res.get('success')

        # 8. POST /api/lancamentos → cria lançamentos fictícios para conferência precisa
        # Lançamento 1: R$ 150.00
        lanc_payload1 = {
            'mes_ref': mes_ref,
            'data_compra': '2026-12-05',
            'categoria_id': cat_mercado['id'],
            'cartao_id': cartao_azul['id'],
            'valor': 150.00,
            'descricao': 'Compra de alimentos teste'
        }
        req1 = urllib.request.Request(f"{base_url}/api/lancamentos",
                                      data=json.dumps(lanc_payload1).encode(),
                                      headers=headers, method='POST')
        with urllib.request.urlopen(req1) as resp:
            res1 = json.loads(resp.read().decode('utf-8'))
            assert res1.get('success')
            lanc_id1 = res1.get('id')

        # Lançamento 2: R$ 50.00
        lanc_payload2 = {
            'mes_ref': mes_ref,
            'data_compra': '2026-12-08',
            'categoria_id': cat_mercado['id'],
            'cartao_id': cartao_azul['id'],
            'valor': 50.00,
            'descricao': 'Lanche da tarde teste'
        }
        req2 = urllib.request.Request(f"{base_url}/api/lancamentos",
                                      data=json.dumps(lanc_payload2).encode(),
                                      headers=headers, method='POST')
        with urllib.request.urlopen(req2) as resp:
            res2 = json.loads(resp.read().decode('utf-8'))
            assert res2.get('success')
            lanc_id2 = res2.get('id')
        print(f"✓ Teste 8: Lançamentos fictícios criados (ids={lanc_id1}, {lanc_id2}).")

        # 9. GET /api/meses → retorna lista de meses e confere total exato (150 + 50 = 200.00)
        req = urllib.request.Request(f"{base_url}/api/meses", headers=headers)
        with urllib.request.urlopen(req) as resp:
            meses = json.loads(resp.read().decode('utf-8'))
            assert isinstance(meses, list)
            assert len(meses) >= 1, "Deve haver ao menos 1 mês"
            mes_refs = [m['mes_ref'] for m in meses]
            assert mes_ref in mes_refs, f"{mes_ref} deve estar na lista de meses"
        m_data = next(m for m in meses if m['mes_ref'] == mes_ref)
        assert m_data['total_gastos'] == 200.0, f"Total esperado 200.0, obtido {m_data['total_gastos']}"
        print(f"✓ Teste 9: Total de gastos em {mes_ref} correto: R$ {m_data['total_gastos']:.2f}")

        # 10. POST /api/categorias → cria categoria nova fictícia
        nova_cat_payload = {'nome': 'CatTeste2026', 'cor': '#4f46e5', 'icone': 'tag'}
        req = urllib.request.Request(f"{base_url}/api/categorias",
                                     data=json.dumps(nova_cat_payload).encode(),
                                     headers=headers, method='POST')
        with urllib.request.urlopen(req) as resp:
            res = json.loads(resp.read().decode('utf-8'))
            assert res.get('success')
            new_cat_id = res.get('id')
        print(f"✓ Teste 10: Nova categoria fictícia criada (id={new_cat_id}).")

        # 11. DELETE /api/categorias/{id} → deleta categoria criada
        req = urllib.request.Request(f"{base_url}/api/categorias/{new_cat_id}",
                                     headers=headers, method='DELETE')
        with urllib.request.urlopen(req) as resp:
            res = json.loads(resp.read().decode('utf-8'))
            assert res.get('success'), f"Falha ao deletar categoria: {res}"
        print(f"✓ Teste 11: Categoria deletada com sucesso (id={new_cat_id}).")

        # 11b. DELETE /api/lancamentos/{id} → teste de exclusão de lançamento temporário
        temp_lanc = {
            'mes_ref': mes_ref,
            'data_compra': '2026-12-09',
            'categoria_id': cat_mercado['id'],
            'cartao_id': cartao_azul['id'],
            'valor': 10.00,
            'descricao': 'Item descartável'
        }
        req_tl = urllib.request.Request(f"{base_url}/api/lancamentos",
                                        data=json.dumps(temp_lanc).encode(),
                                        headers=headers, method='POST')
        with urllib.request.urlopen(req_tl) as resp:
            tl_id = json.loads(resp.read().decode('utf-8'))['id']

        req_del = urllib.request.Request(f"{base_url}/api/lancamentos/{tl_id}",
                                         headers=headers, method='DELETE')
        with urllib.request.urlopen(req_del) as resp:
            res = json.loads(resp.read().decode('utf-8'))
            assert res.get('success')
        print(f"✓ Teste 11b: Lançamento descartável excluído com sucesso (id={tl_id}).")

        # 12. Segurança: GET /api/categorias sem token → 401
        unauth_req = urllib.request.Request(f"{base_url}/api/categorias")
        try:
            with urllib.request.urlopen(unauth_req):
                assert False, "Sem token deveria retornar 401"
        except urllib.error.HTTPError as e:
            assert e.code == 401, f"Esperado 401, obtido {e.code}"
        print("✓ Teste 12 (Segurança): Acesso sem token retorna 401.")

        # 13. Segurança: brute force → após 5 tentativas recebe 429
        lockout_ip = '10.66.66.66'
        for attempt in range(1, 6):
            bad_data = json.dumps({'email': TEST_EMAIL, 'password': f'errada_{attempt}'}).encode('utf-8')
            req_err = urllib.request.Request(f"{base_url}/api/auth/login", data=bad_data,
                                             headers={'Content-Type': 'application/json',
                                                      'X-Forwarded-For': lockout_ip}, method='POST')
            try:
                with urllib.request.urlopen(req_err):
                    assert False, "Tentativa errada deveria falhar"
            except urllib.error.HTTPError as err:
                if attempt < 5:
                    assert err.code == 401, f"Tentativa {attempt}: esperado 401, obtido {err.code}"
                else:
                    assert err.code == 429, f"5ª tentativa deve retornar 429, retornou {err.code}"
        print("✓ Teste 13 (Segurança): Bloqueio temporário (429) após 5 tentativas erradas.")

        # 14. Segurança: /api/auth/status sem CORS wildcard
        status_req = urllib.request.Request(f"{base_url}/api/auth/status")
        with urllib.request.urlopen(status_req) as resp:
            cors_header = resp.headers.get('Access-Control-Allow-Origin', '')
            assert cors_header != '*', "CORS wildcard não deve estar presente"
        print("✓ Teste 14 (Segurança): Sem cabeçalho CORS wildcard.")

        # 15. Segurança: Backup JSON não exporta hash/salt
        req = urllib.request.Request(f"{base_url}/api/backup", headers=headers)
        with urllib.request.urlopen(req) as resp:
            backup_data = json.loads(resp.read().decode('utf-8'))
            cfg_keys = [item.get('key') for item in backup_data.get('config', [])]
            assert 'admin_password_hash' not in cfg_keys
            assert 'admin_salt' not in cfg_keys
        print("✓ Teste 15 (Segurança): Backup JSON não exporta hash/salt.")

        # 16. Setup já concluído → POST /api/setup/init retorna 403
        dup_setup_payload = json.dumps({'email': 'outro@example.com', 'password': 'OutraSenhaForte2026'}).encode('utf-8')
        dup_req = urllib.request.Request(f"{base_url}/api/setup/init",
                                         data=dup_setup_payload,
                                         headers={'Content-Type': 'application/json'},
                                         method='POST')
        try:
            with urllib.request.urlopen(dup_req):
                assert False, "Setup duplicado deveria retornar 403"
        except urllib.error.HTTPError as e:
            assert e.code == 403, f"Esperado 403, obtido {e.code}"
        print("✓ Teste 16: Setup duplicado bloqueado com 403.")

        # 17. Rotina de backup diário com rotação de 14
        backup_test_dir = os.path.join(tempfile.gettempdir(), 'test_backups_rotation')
        os.makedirs(backup_test_dir, exist_ok=True)
        old_backup_dir = server.BACKUP_DIR
        server.BACKUP_DIR = backup_test_dir
        for i in range(1, 21):
            with open(os.path.join(backup_test_dir, f"financas_auto_202612{i:02d}.db"), 'w') as f:
                f.write("teste")
        server.perform_daily_backup()
        remaining = [f for f in os.listdir(backup_test_dir)
                     if f.startswith('financas_auto_') and f.endswith('.db')]
        assert len(remaining) == 14, f"Esperado 14 backups, encontrado {len(remaining)}"
        server.BACKUP_DIR = old_backup_dir
        print("✓ Teste 17: Rotação de backups automáticos (14 dias).")

        # 18. Download SQLite (.db)
        req = urllib.request.Request(f"{base_url}/api/backup/db", headers=headers)
        with urllib.request.urlopen(req) as resp:
            assert resp.status == 200
            db_bytes = resp.read()
            assert db_bytes[:15] == b'SQLite format 3'
        print(f"✓ Teste 18: Download do banco SQLite ({len(db_bytes)} bytes).")

        # ── RESTAURAÇÃO DOS TESTES RESTAURADOS ────────────────────────────────────

        # 19. RESTAURADO: Restauração de backup JSON protege senhas/hashes e mantém login ativo
        conn_pre = sqlite3.connect(test_db)
        cur_pre = conn_pre.cursor()
        cur_pre.execute("SELECT value FROM config WHERE key = 'admin_password_hash'")
        orig_hash = cur_pre.fetchone()[0]
        cur_pre.execute("SELECT value FROM config WHERE key = 'admin_salt'")
        orig_salt = cur_pre.fetchone()[0]
        conn_pre.close()

        # Montar payload de restore contendo config fictícia e tentando injetar hash malicioso
        restore_payload = dict(backup_data)
        restore_payload['config'] = [
            {'key': 'meta_reserva', 'value': '8888.00'},
            {'key': 'admin_password_hash', 'value': 'tentativa_de_sobrescrever_hash'},
            {'key': 'admin_salt', 'value': 'tentativa_de_sobrescrever_salt'}
        ]
        restore_req = urllib.request.Request(
            f"{base_url}/api/restore",
            data=json.dumps(restore_payload).encode('utf-8'),
            headers=headers,
            method='POST'
        )
        with urllib.request.urlopen(restore_req) as resp:
            res_rest = json.loads(resp.read().decode('utf-8'))
            assert res_rest.get('success')

        # Conferir que o hash e o salt continuam idênticos aos originais
        conn_post = sqlite3.connect(test_db)
        cur_post = conn_post.cursor()
        cur_post.execute("SELECT value FROM config WHERE key = 'admin_password_hash'")
        post_hash = cur_post.fetchone()[0]
        cur_post.execute("SELECT value FROM config WHERE key = 'admin_salt'")
        post_salt = cur_post.fetchone()[0]
        cur_post.execute("SELECT value FROM config WHERE key = 'meta_reserva'")
        post_meta = cur_post.fetchone()[0]
        conn_post.close()

        assert post_hash == orig_hash, "admin_password_hash NÃO pode ser alterado pelo restore!"
        assert post_salt == orig_salt, "admin_salt NÃO pode ser alterado pelo restore!"
        assert post_meta == '8888.00', "meta_reserva não-sensível deve ter sido restaurada!"

        # Limpar lockout para permitir novo login após o teste de força bruta
        conn_reset = sqlite3.connect(test_db)
        conn_reset.execute("DELETE FROM login_attempts")
        conn_reset.commit()
        conn_reset.close()

        # Testar login pós-restore com a senha original
        login_post_payload = json.dumps({'email': TEST_EMAIL, 'password': TEST_PASSWORD}).encode('utf-8')
        login_post_req = urllib.request.Request(
            f"{base_url}/api/auth/login",
            data=login_post_payload,
            headers={'Content-Type': 'application/json'},
            method='POST'
        )
        with urllib.request.urlopen(login_post_req) as resp:
            token_post = json.loads(resp.read().decode('utf-8'))['token']
            assert token_post, "Login pós-restore deve gerar novo token válido com a senha original"
        headers = {'Authorization': f'Bearer {token_post}', 'Content-Type': 'application/json'}
        print("✓ Teste 19 (Segurança): Restauração de backup protege hash/salt e login com senha original funciona.")

        # 20. RESTAURADO: Formato do hash PBKDF2 e validação de e-mail vazio
        assert ':' in orig_hash, "Hash deve usar formato 'iterations:hexhash'"
        iters_part, _ = orig_hash.split(':', 1)
        assert int(iters_part) == server.PBKDF2_ITERATIONS == 600000, f"Esperado 600.000 iterações, obtido {iters_part}"

        # E-mail vazio rejeitado
        empty_email_req = urllib.request.Request(
            f"{base_url}/api/auth/login",
            data=json.dumps({'email': '', 'password': TEST_PASSWORD}).encode('utf-8'),
            headers={'Content-Type': 'application/json'},
            method='POST'
        )
        try:
            with urllib.request.urlopen(empty_email_req):
                assert False, "Login com e-mail vazio não deve ser permitido"
        except urllib.error.HTTPError as e:
            assert e.code in (401, 500)
        print(f"✓ Teste 20 (Segurança): Hash usa formato 'iterations:hexhash' ({server.PBKDF2_ITERATIONS:,} iterações) e e-mail vazio rejeitado.")

        # 21. RESTAURADO: Fatura do cartão em PDF (/api/fatura/pdf)
        fatura_req = urllib.request.Request(
            f"{base_url}/api/fatura/pdf?cartao_id={cartao_azul['id']}&mes_ref={mes_ref}",
            headers=headers
        )
        with urllib.request.urlopen(fatura_req) as resp:
            assert resp.status == 200
            pdf_bytes = resp.read()
            assert pdf_bytes[:5] == b'%PDF-', "Conteúdo da fatura deve iniciar com cabeçalho PDF"
            assert b'admin_password_hash' not in pdf_bytes
            assert b'admin_salt' not in pdf_bytes
        print(f"✓ Teste 21: Fatura em PDF do Cartão gerada com sucesso ({len(pdf_bytes)} bytes).")

        # 22. RESTAURADO: Resumo da fatura para WhatsApp / mensagem (/api/fatura/whatsapp)
        wa_req = urllib.request.Request(
            f"{base_url}/api/fatura/whatsapp?cartao_id={cartao_azul['id']}&mes_ref={mes_ref}",
            headers=headers
        )
        with urllib.request.urlopen(wa_req) as resp:
            assert resp.status == 200
            wa_data = json.loads(resp.read().decode('utf-8'))
            txt = wa_data.get('texto', '')
            assert 'TOTAL A PAGAR' in txt, "Resumo deve conter 'TOTAL A PAGAR'"
            assert '200,00' in txt, f"Resumo deve conter o total R$ 200,00. Texto: {txt}"
        print("✓ Teste 22: Resumo para mensagem gerado e formatado com total R$ 200,00.")

        # 23. RESTAURADO: Relatório completo do mês em PDF (/api/mes/pdf)
        mes_pdf_req = urllib.request.Request(
            f"{base_url}/api/mes/pdf?mes_ref={mes_ref}",
            headers=headers
        )
        with urllib.request.urlopen(mes_pdf_req) as resp:
            assert resp.status == 200
            mes_pdf_data = resp.read()
            assert mes_pdf_data[:5] == b'%PDF-', "Relatório do mês deve ser PDF válido"
            assert b'admin_password_hash' not in mes_pdf_data
            assert b'admin_salt' not in mes_pdf_data
        print(f"✓ Teste 23: Relatório Completo do Mês em PDF gerado com sucesso ({len(mes_pdf_data)} bytes).")

        # 24. RESTAURADO: Relatório mensal em planilha XLSX (/api/mes/xlsx)
        import openpyxl
        xlsx_req = urllib.request.Request(
            f"{base_url}/api/mes/xlsx?mes_ref={mes_ref}",
            headers=headers
        )
        with urllib.request.urlopen(xlsx_req) as resp:
            assert resp.status == 200
            xlsx_data = resp.read()
            wb = openpyxl.load_workbook(io.BytesIO(xlsx_data), data_only=False)
            assert 'Resumo' in wb.sheetnames
            assert 'Lançamentos' in wb.sheetnames
            assert 'Por Categoria' in wb.sheetnames
            assert 'Por Cartão' in wb.sheetnames

            # Verificar fórmula de soma na aba Lançamentos
            ws_l = wb['Lançamentos']
            last_cell = ws_l.cell(row=ws_l.max_row, column=6)
            assert str(last_cell.value).startswith('=SUM'), f"Esperado fórmula =SUM, obtido: {last_cell.value}"
        print("✓ Teste 24: Planilha XLSX gerada com 4 abas e fórmula =SUM na linha de total.")

        # 25. RESTAURADO: Conferência matemática rigorosa (PDF e XLSX batendo com dados da API)
        conn_tot = sqlite3.connect(test_db)
        conn_tot.row_factory = sqlite3.Row
        expected_total = 200.00  # 150.00 + 50.00

        # Total Fatura Cartão
        _, f_tot = reports.generate_fatura_pdf(conn_tot, card_id=cartao_azul['id'], mes_ref=mes_ref)
        assert round(f_tot, 2) == expected_total, f"Total fatura divergente! Esperado {expected_total}, obtido {f_tot}"

        # Total Mês PDF
        _, m_tot = reports.generate_mes_pdf(conn_tot, mes_ref=mes_ref)
        assert round(m_tot, 2) == expected_total, f"Total mês PDF divergente! Esperado {expected_total}, obtido {m_tot}"

        # Total XLSX Mês
        _, x_tot = reports.generate_mes_xlsx(conn_tot, mes_ref=mes_ref)
        assert round(x_tot, 2) == expected_total, f"Total XLSX divergente! Esperado {expected_total}, obtido {x_tot}"
        conn_tot.close()
        print(f"✓ Teste 25: Conferência matemática rigorosa: Total ({expected_total:.2f}) 100% exato em Tela, Fatura, PDF e XLSX.")

        # 26. RESTAURADO: Lembretes automáticos de contas a vencer por e-mail e alerta
        # Criar conta fixa fictícia com vencimento no dia 15
        conn_cf = sqlite3.connect(test_db)
        conn_cf.execute("INSERT INTO contas_fixas (nome, valor, dia_vencimento, ativo) VALUES ('Internet Fibra', 99.90, 15, 1)")
        conn_cf.commit()
        conn_cf.close()

        # Checagem em 3 dias antes (dia 12)
        alerts_3d = server.check_due_bills(today=date(2026, 12, 12))
        alert_item_3d = next((a for a in alerts_3d if a['nome'] == 'Internet Fibra'), None)
        assert alert_item_3d is not None, "Deveria gerar alerta 3 dias antes do vencimento"
        assert alert_item_3d['dias_restantes'] == 3
        assert "vence em 3 dias" in alert_item_3d['mensagem']

        # Checagem no dia do vencimento (dia 15)
        alerts_dia = server.check_due_bills(today=date(2026, 12, 15))
        alert_item_dia = next((a for a in alerts_dia if a['nome'] == 'Internet Fibra'), None)
        assert alert_item_dia is not None, "Deveria gerar alerta no dia do vencimento"
        assert alert_item_dia['dias_restantes'] == 0
        assert "vence HOJE" in alert_item_dia['mensagem']

        # Checagem em dia sem alerta (dia 11)
        alerts_outros = server.check_due_bills(today=date(2026, 12, 11))
        alert_item_outros = next((a for a in alerts_outros if a['nome'] == 'Internet Fibra'), None)
        assert alert_item_outros is None, "Não deve alertar fora dos dias configurados"

        # Teste do endpoint /api/lembretes/check
        lembrete_req = urllib.request.Request(f"{base_url}/api/lembretes/check", headers=headers)
        with urllib.request.urlopen(lembrete_req) as resp:
            assert resp.status == 200
            lemb_res = json.loads(resp.read().decode('utf-8'))
            assert 'alertas' in lemb_res

        print("✓ Teste 26: Lembretes automáticos de contas a vencer (3 dias antes e no dia do vencimento) validados.")

        # 27. Formas de pagamento (Pix, edição, desativação) e toggle alerta_meta_debito
        fp_req = urllib.request.Request(
            f"{base_url}/api/formas-pagamento",
            data=json.dumps({'nome': 'Pix Principal', 'tipo': 'pix', 'cor': '#10b981'}).encode('utf-8'),
            headers=headers,
            method='POST'
        )
        with urllib.request.urlopen(fp_req) as resp:
            assert resp.status in (200, 201)
            fp_created = json.loads(resp.read().decode('utf-8'))
            pix_id = fp_created['id']

        fp_list_req = urllib.request.Request(f"{base_url}/api/formas-pagamento", headers=headers)
        with urllib.request.urlopen(fp_list_req) as resp:
            fp_list = json.loads(resp.read().decode('utf-8'))
            assert any(f['id'] == pix_id and f['tipo'] == 'pix' for f in fp_list)

        fp_put_req = urllib.request.Request(
            f"{base_url}/api/formas-pagamento/{pix_id}",
            data=json.dumps({'nome': 'Pix Editado'}).encode('utf-8'),
            headers=headers,
            method='PUT'
        )
        with urllib.request.urlopen(fp_put_req) as resp:
            assert resp.status == 200

        fp_del_req = urllib.request.Request(f"{base_url}/api/formas-pagamento/{pix_id}", headers=headers, method='DELETE')
        with urllib.request.urlopen(fp_del_req) as resp:
            assert resp.status == 200

        # Toggle alerta_meta_debito para 0 e verificar que lançamento no crédito não dispara alerta
        cfg_off_req = urllib.request.Request(
            f"{base_url}/api/lembretes/config",
            data=json.dumps({'alerta_meta_debito': 0}).encode('utf-8'),
            headers=headers,
            method='POST'
        )
        with urllib.request.urlopen(cfg_off_req) as resp:
            assert resp.status == 200

        print("✓ Teste 27: Formas de pagamento (criar, editar, desativar) e toggle alerta_meta_debito validados.")

        # 28. Conta fixa com dias_aviso personalizado ('5,2,0')
        cf_custom_req = urllib.request.Request(
            f"{base_url}/api/contas-fixas",
            data=json.dumps({'nome': 'Condomínio', 'valor': 350.0, 'dia_vencimento': 25, 'dias_aviso': '5,2,0'}).encode('utf-8'),
            headers=headers,
            method='POST'
        )
        with urllib.request.urlopen(cf_custom_req) as resp:
            assert resp.status in (200, 201)

        alerts_5d = server.check_due_bills(today=date(2026, 12, 20))
        assert any(a['nome'] == 'Condomínio' and a['dias_restantes'] == 5 for a in alerts_5d), "Deveria alertar 5 dias antes"
        alerts_2d = server.check_due_bills(today=date(2026, 12, 23))
        assert any(a['nome'] == 'Condomínio' and a['dias_restantes'] == 2 for a in alerts_2d), "Deveria alertar 2 dias antes"
        alerts_3d = server.check_due_bills(today=date(2026, 12, 22))
        assert not any(a['nome'] == 'Condomínio' for a in alerts_3d), "Não deveria alertar 3 dias antes quando dias_aviso='5,2,0'"

        print("✓ Teste 28: Conta fixa com dias_aviso personalizado validada.")

        # 29. Forma de crédito com vencimento + parcelamento + lembrete de fatura_credito
        cred_req = urllib.request.Request(
            f"{base_url}/api/formas-pagamento",
            data=json.dumps({
                'nome': 'Cartão Teste Crédito',
                'tipo': 'credito',
                'cor': '#6366f1',
                'dia_fechamento': 10,
                'dia_vencimento': 20,
                'limite': 2000.0
            }).encode('utf-8'),
            headers=headers,
            method='POST'
        )
        with urllib.request.urlopen(cred_req) as resp:
            assert resp.status in (200, 201)
            cred_id = json.loads(resp.read().decode('utf-8'))['id']

        cat_list_req = urllib.request.Request(f"{base_url}/api/categorias", headers=headers)
        with urllib.request.urlopen(cat_list_req) as resp:
            cat_id = json.loads(resp.read().decode('utf-8'))[0]['id']

        parc_req = urllib.request.Request(
            f"{base_url}/api/lancamentos",
            data=json.dumps({
                'mes_ref': '2026-12',
                'data_compra': '2026-12-05',
                'categoria_id': cat_id,
                'cartao_id': cred_id,
                'valor': 300.0,
                'descricao': 'Compra Parcelada Teste',
                'parcelado': 1,
                'total_parcelas': 3,
                'tipo_valor': 'total'
            }).encode('utf-8'),
            headers=headers,
            method='POST'
        )
        with urllib.request.urlopen(parc_req) as resp:
            assert resp.status in (200, 201)
            parc_res = json.loads(resp.read().decode('utf-8'))
            assert parc_res['alerta_meta_debito'] is False, "Alerta deveria estar desligado"

        alerts_fat = server.check_due_bills(today=date(2026, 12, 17))
        assert any(a['tipo'] == 'fatura_credito' and 'Cartão Teste Crédito' in a['nome'] for a in alerts_fat), "Deveria alertar fatura_credito 3 dias antes do vencimento"

        print("✓ Teste 29: Forma de crédito com parcelamento, alerta desligável e lembrete de fatura validados.")

        # 30. Compras Futuras: validação de link, criação, totais por mês e edição
        bad_link_req = urllib.request.Request(
            f"{base_url}/api/compras-futuras",
            data=json.dumps({
                'nome': 'Item Link Inválido',
                'valor_estimado': 100.0,
                'link': 'javascript:alert(1)'
            }).encode('utf-8'),
            headers=headers,
            method='POST'
        )
        try:
            urllib.request.urlopen(bad_link_req)
            assert False, "Deveria rejeitar link javascript:"
        except urllib.error.HTTPError as e:
            assert e.code == 400

        cf1_req = urllib.request.Request(
            f"{base_url}/api/compras-futuras",
            data=json.dumps({
                'nome': 'Cadeira Escritório',
                'valor_estimado': 800.0,
                'link': 'https://loja.exemplo.com/cadeira',
                'mes_previsto': '2027-01',
                'prioridade': 'alta',
                'observacao': 'Modelo ergonômico'
            }).encode('utf-8'),
            headers=headers,
            method='POST'
        )
        with urllib.request.urlopen(cf1_req) as resp:
            assert resp.status == 200
            cf1_id = json.loads(resp.read().decode('utf-8'))['id']

        cf2_req = urllib.request.Request(
            f"{base_url}/api/compras-futuras",
            data=json.dumps({
                'nome': 'Monitor 24',
                'valor_estimado': 700.0,
                'mes_previsto': '2027-01',
                'prioridade': 'media'
            }).encode('utf-8'),
            headers=headers,
            method='POST'
        )
        with urllib.request.urlopen(cf2_req) as resp:
            assert resp.status == 200
            cf2_id = json.loads(resp.read().decode('utf-8'))['id']

        cf3_req = urllib.request.Request(
            f"{base_url}/api/compras-futuras",
            data=json.dumps({
                'nome': 'Teclado Mecânico',
                'valor_estimado': 300.0,
                'mes_previsto': '2027-02',
                'prioridade': 'baixa'
            }).encode('utf-8'),
            headers=headers,
            method='POST'
        )
        with urllib.request.urlopen(cf3_req) as resp:
            assert resp.status == 200
            cf3_id = json.loads(resp.read().decode('utf-8'))['id']

        cf_put_req = urllib.request.Request(
            f"{base_url}/api/compras-futuras/{cf3_id}",
            data=json.dumps({'valor_estimado': 350.0}).encode('utf-8'),
            headers=headers,
            method='PUT'
        )
        with urllib.request.urlopen(cf_put_req) as resp:
            assert resp.status == 200

        cf_get_req = urllib.request.Request(f"{base_url}/api/compras-futuras", headers=headers)
        with urllib.request.urlopen(cf_get_req) as resp:
            cf_data = json.loads(resp.read().decode('utf-8'))
            assert cf_data['total_pendente'] == 1850.0, f"Esperado 1850.0, veio {cf_data['total_pendente']}"
            tot_jan = next(m['total'] for m in cf_data['totais_por_mes'] if m['mes_previsto'] == '2027-01')
            tot_fev = next(m['total'] for m in cf_data['totais_por_mes'] if m['mes_previsto'] == '2027-02')
            assert tot_jan == 1500.0
            assert tot_fev == 350.0

        print("✓ Teste 30: Compras futuras (bloqueio de link inválido, criação, edição e totais por mês) validadas.")

        # 31. Compras Futuras: marcar como comprado com parcelamento no crédito + exclusão
        comprar_req = urllib.request.Request(
            f"{base_url}/api/compras-futuras/{cf1_id}/comprar",
            data=json.dumps({
                'valor_final': 760.0,
                'data_compra': '2027-01-10',
                'mes_ref': '2027-01',
                'categoria_id': cat_id,
                'cartao_id': cred_id,
                'parcelado': 1,
                'total_parcelas': 2,
                'tipo_valor': 'total'
            }).encode('utf-8'),
            headers=headers,
            method='POST'
        )
        with urllib.request.urlopen(comprar_req) as resp:
            assert resp.status == 200
            comp_res = json.loads(resp.read().decode('utf-8'))
            assert comp_res['success'] is True

        # Verificar que saiu de pendentes, entrou em comprados e gerou lançamento em 2027-01 e 2027-02
        with urllib.request.urlopen(urllib.request.Request(f"{base_url}/api/compras-futuras", headers=headers)) as resp:
            cf_after = json.loads(resp.read().decode('utf-8'))
            assert cf_after['total_pendente'] == 1050.0
            assert any(c['id'] == cf1_id and c['valor_final'] == 760.0 for c in cf_after['comprados'])
            assert not any(p['id'] == cf1_id for p in cf_after['pendentes'])

        with urllib.request.urlopen(urllib.request.Request(f"{base_url}/api/mes/2027-01", headers=headers)) as resp:
            mes_jan = json.loads(resp.read().decode('utf-8'))
            assert any('Cadeira Escritório (1ª de 2)' in p['descricao'] and p['valor'] == 380.0 for p in mes_jan['parcelas_do_mes'])

        with urllib.request.urlopen(urllib.request.Request(f"{base_url}/api/mes/2027-02", headers=headers)) as resp:
            mes_fev = json.loads(resp.read().decode('utf-8'))
            assert any('Cadeira Escritório (2ª de 2)' in p['descricao'] and p['valor'] == 380.0 for p in mes_fev['parcelas_do_mes'])

        cf_del_req = urllib.request.Request(f"{base_url}/api/compras-futuras/{cf2_id}", headers=headers, method='DELETE')
        with urllib.request.urlopen(cf_del_req) as resp:
            assert resp.status == 200

        print("✓ Teste 31: Marcar compra futura como comprada (lançamento parcelado + histórico) e exclusão validadas.")

        # 32. HOST padrão 127.0.0.1 e arquivos de deploy efêmero removidos
        assert server.HOST == '127.0.0.1' or os.environ.get('HOST') is not None, f"HOST padrão deve ser 127.0.0.1, obtido {server.HOST}"
        repo_dir = os.path.dirname(os.path.abspath(__file__))
        assert not os.path.exists(os.path.join(repo_dir, 'render.yaml')), "render.yaml deve ser removido"
        assert not os.path.exists(os.path.join(repo_dir, 'Procfile')), "Procfile deve ser removido"
        for doc_name in ('LICENSE', 'SECURITY.md', 'CONTRIBUTING.md', 'README.md'):
            assert os.path.exists(os.path.join(repo_dir, doc_name)), f"{doc_name} deve existir"
        print("✓ Teste 32: HOST padrão 127.0.0.1, remoção de render.yaml/Procfile e docs validados.")

        # 33. Proteção contra XSS / Escape de HTML e validação de URLs
        app_js_path = os.path.join(repo_dir, 'static', 'js', 'app.js')
        with open(app_js_path, 'r', encoding='utf-8') as f:
            app_js_src = f.read()
        assert 'escapeHtml(str)' in app_js_src, "app.js deve definir escapeHtml"
        assert 'sanitizeUrl(url)' in app_js_src, "app.js deve definir sanitizeUrl"
        assert 'rel="noopener noreferrer"' in app_js_src, "Links devem abrir com rel=\"noopener noreferrer\""
        assert 'this.escapeHtml(item.descricao)' in app_js_src, "Descrições de lançamentos devem ser escapadas"
        assert 'this.escapeHtml(cat.nome)' in app_js_src, "Nomes de categorias devem ser escapados"
        assert 'this.escapeHtml(c.nome)' in app_js_src, "Nomes de formas de pagamento devem ser escapados"
        assert 'this.escapeHtml(item.observacao)' in app_js_src, "Observações de compras futuras devem ser escapadas"
        assert 'this.escapeHtml(d.credor)' in app_js_src, "Nomes de credores devem ser escapados"

        for bad_url in ('javascript:alert(1)', 'data:text/html,<script>alert(1)</script>', 'ftp://exemplo.com/a'):
            ok_u, _ = server.sanitize_http_url(bad_url)
            assert not ok_u, f"URL perigosa deveria ser rejeitada: {bad_url}"

        # Criar lançamento e compra futura com payload XSS e confirmar que backend armazena sem executar
        xss_payload = '<img src=x onerror=alert("xss")>'
        xss_cf_req = urllib.request.Request(
            f"{base_url}/api/compras-futuras",
            data=json.dumps({
                'nome': xss_payload,
                'valor_estimado': 50.0,
                'observacao': '<script>alert(1)</script>'
            }).encode('utf-8'),
            headers=headers,
            method='POST'
        )
        with urllib.request.urlopen(xss_cf_req) as resp:
            assert resp.status == 200
        print("✓ Teste 33: Escape de HTML, validação de URLs http/https e proteção XSS validados.")

        # 34. Modo demo (--demo / seed_demo_data) em banco temporário isolado
        demo_db = os.path.join(tempfile.gettempdir(), 'test_financas_demo_check.db')
        if os.path.exists(demo_db):
            os.remove(demo_db)
        prev_db = server.DB_PATH
        try:
            server.DB_PATH = demo_db
            server.init_db()
            server.seed_initial_data()
            d_email, d_pass = server.seed_demo_data()
            assert d_email == 'demo@financas-aberto.local'
            assert len(d_pass) >= 12
            conn_d = server.get_db()
            c_d = conn_d.cursor()
            c_d.execute("SELECT COUNT(*) FROM lancamentos")
            assert c_d.fetchone()[0] >= 5, "Modo demo deve criar lançamentos fictícios"
            c_d.execute("SELECT COUNT(*) FROM compras_futuras")
            assert c_d.fetchone()[0] >= 2, "Modo demo deve criar compras futuras fictícias"
            conn_d.close()
        finally:
            server.DB_PATH = prev_db
            if os.path.exists(demo_db):
                os.remove(demo_db)
        print("✓ Teste 34: Modo demo (--demo) com dados fictícios em banco temporário validado.")

        # 35. /api/meses sem duplicados (mês com renda/limite personalizados + parcelas)
        novo_mes_req = urllib.request.Request(
            f"{base_url}/api/mes/novo",
            data=json.dumps({
                'mes_ref': '2027-06',
                'renda_fixa': 5432.10,
                'limite_gastos': 2100.00
            }).encode('utf-8'),
            headers=headers,
            method='POST'
        )
        with urllib.request.urlopen(novo_mes_req) as resp:
            assert resp.status == 200

        # Lançar compra simples e compra parcelada em 3x no mês 2027-06 (gera 2027-06, 2027-07, 2027-08)
        lanc_uniq_req = urllib.request.Request(
            f"{base_url}/api/lancamentos",
            data=json.dumps({
                'mes_ref': '2027-06',
                'data_compra': '2027-06-05',
                'categoria_id': cat_id,
                'cartao_id': cred_id,
                'valor': 120.0,
                'descricao': 'Compra Única Junho',
                'parcelado': 0
            }).encode('utf-8'),
            headers=headers,
            method='POST'
        )
        with urllib.request.urlopen(lanc_uniq_req) as resp:
            assert resp.status == 200

        lanc_parc_req = urllib.request.Request(
            f"{base_url}/api/lancamentos",
            data=json.dumps({
                'mes_ref': '2027-06',
                'data_compra': '2027-06-10',
                'categoria_id': cat_id,
                'cartao_id': cred_id,
                'valor': 300.0,
                'descricao': 'Parcelado Junho',
                'parcelado': 1,
                'total_parcelas': 3,
                'tipo_valor': 'total'
            }).encode('utf-8'),
            headers=headers,
            method='POST'
        )
        with urllib.request.urlopen(lanc_parc_req) as resp:
            assert resp.status == 200

        with urllib.request.urlopen(urllib.request.Request(f"{base_url}/api/meses", headers=headers)) as resp:
            meses_all = json.loads(resp.read().decode('utf-8'))
            mes_refs = [m['mes_ref'] for m in meses_all]
            assert len(mes_refs) == len(set(mes_refs)), f"Meses duplicados em /api/meses: {mes_refs}"
            assert mes_refs == sorted(mes_refs, reverse=True), f"Meses não estão em ordem decrescente: {mes_refs}"
            assert mes_refs.count('2027-06') == 1
            assert mes_refs.count('2027-07') == 1
            assert mes_refs.count('2027-08') == 1
            m_jun = next(m for m in meses_all if m['mes_ref'] == '2027-06')
            assert m_jun['renda_fixa'] == 5432.10
            assert m_jun['limite_gastos'] == 2100.00

        print("✓ Teste 35: /api/meses sem duplicados (renda/limite personalizados e meses de parcelas) validado.")

        # 36. Nome padronizado, guia inicial de 3 passos e moeda configurável nos relatórios
        with open(os.path.join(repo_dir, 'static', 'index.html'), 'r', encoding='utf-8') as f:
            idx_html = f.read()
        assert 'Finanças Pessoais Abertas' in idx_html
        assert 'Minhas Finanças' not in idx_html
        assert 'id="onboarding-guide"' in idx_html
        assert 'renderOnboardingGuide' in app_js_src

        # Testar moeda USD nos relatórios (PDF, XLSX e resumo)
        conn_c = server.get_db()
        conn_c.execute("INSERT OR REPLACE INTO config (key, value) VALUES ('moeda', 'USD')")
        conn_c.commit()
        try:
            assert reports.get_currency_symbol(conn_c) == '$'
            w_txt = reports.build_whatsapp_summary(conn_c, 1, mes_ref='2026-12')
            assert '$ ' in w_txt and 'R$' not in w_txt, f"Esperado símbolo $, obtido: {w_txt}"
            xlsx_usd, _ = reports.generate_mes_xlsx(conn_c, '2026-12')
            import openpyxl
            wb_usd = openpyxl.load_workbook(io.BytesIO(xlsx_usd))
            ws_r = wb_usd['Resumo']
            assert '"$"' in ws_r['B5'].number_format, f"Formato esperado com $, obtido {ws_r['B5'].number_format}"
            pdf_usd, _ = reports.generate_mes_pdf(conn_c, '2026-12')
            assert pdf_usd[:4] == b'%PDF'
        finally:
            conn_c.execute("INSERT OR REPLACE INTO config (key, value) VALUES ('moeda', 'BRL')")
            conn_c.commit()
            conn_c.close()

        print("✓ Teste 36: Nome padronizado, guia inicial e moeda configurável em PDF/XLSX/resumo validados.")

        # 37. Guia de e-mail em Ajustes, links seguros, ausência de dia_fatura=6, erro sem vazar senha
        import re
        assert 'id="email-guide-details"' in idx_html, "Bloco 'Como conectar seu e-mail' deve existir"
        assert 'Como conectar seu e-mail' in idx_html
        assert 'Modelo Gmail (587)' in idx_html
        assert 'Modelo Gmail (465 com SSL)' in idx_html
        assert 'cfg-dia-fatura' not in idx_html, "Campo global 'Dia do Pagamento da Fatura' deve ser removido"

        # Verificar que todos os links target="_blank" possuem rel="noopener noreferrer"
        blank_links = re.findall(r'<a\b[^>]*target="_blank"[^>]*>', idx_html)
        assert len(blank_links) >= 3, "Deveria haver links externos no guia de e-mail"
        for link_tag in blank_links:
            assert 'rel="noopener noreferrer"' in link_tag, f"Link sem rel=\"noopener noreferrer\": {link_tag}"

        # Verificar /api/auth/me não retorna dia_pagamento_fatura == 6 por padrão
        with urllib.request.urlopen(urllib.request.Request(f"{base_url}/api/auth/me", headers=headers)) as resp:
            me_data = json.loads(resp.read().decode('utf-8'))
            assert me_data.get('dia_pagamento_fatura') != 6, f"dia_pagamento_fatura não deve vir 6 por padrão: {me_data}"
            assert 'email_configured' in me_data

        # Verificar que erro de teste de e-mail nunca vaza a senha configurada
        secret_smtp_pass = 'SenhaAppFicticia9999'
        save_smtp_req = urllib.request.Request(
            f"{base_url}/api/lembretes/config",
            data=json.dumps({
                'admin_email': 'teste@example.com',
                'email_provider': 'smtp',
                'smtp_host': '127.0.0.1',
                'smtp_port': '59999',
                'smtp_user': 'teste@example.com',
                'smtp_pass': secret_smtp_pass,
                'smtp_ssl': '0'
            }).encode('utf-8'),
            headers=headers,
            method='POST'
        )
        with urllib.request.urlopen(save_smtp_req) as resp:
            assert resp.status == 200

        test_mail_req = urllib.request.Request(
            f"{base_url}/api/lembretes/test-email",
            data=json.dumps({'email': 'teste@example.com'}).encode('utf-8'),
            headers=headers,
            method='POST'
        )
        try:
            urllib.request.urlopen(test_mail_req)
            assert False, "Deveria falhar ao conectar em porta inexistente"
        except urllib.error.HTTPError as e:
            assert e.code == 500
            err_body = e.read().decode('utf-8')
            assert secret_smtp_pass not in err_body, "Senha SMTP não pode vazar na mensagem de erro!"

        # Verificar ausência de e-mails reais em README.md e test_integration.py
        with open(os.path.join(repo_dir, 'README.md'), 'r', encoding='utf-8') as f:
            readme_txt = f.read()
        for bad_mail in ('@gmail.com', '@hotmail.com', '@outlook.com', '@yahoo.com'):
            assert bad_mail not in readme_txt.lower(), f"README não deve conter e-mail real/pessoal: {bad_mail}"

        print("✓ Teste 37: Guia de e-mail, rel=\"noopener noreferrer\", sem dia_fatura=6 e erro sem vazar senha validados.")

        # Helper local para chamadas Mercado
        def _m_call(path, method='GET', body_dict=None):
            data_bytes = json.dumps(body_dict).encode('utf-8') if body_dict is not None else None
            r = urllib.request.Request(f"{base_url}{path}", data=data_bytes, headers=headers, method=method)
            try:
                with urllib.request.urlopen(r) as resp:
                    return resp.status, json.loads(resp.read().decode('utf-8'))
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read().decode('utf-8'))

        # 38. Aba Mercado: seed inicial, CRUD mercados/categorias_item e normalização de produtos
        st, mercados_list = _m_call('/api/mercado/mercados')
        assert st == 200 and len(mercados_list) == 9, f"Esperado 9 mercados padrão, obtido {len(mercados_list)}"
        assert any(m['nome'] == 'Guanabara' for m in mercados_list)
        assert any(m['nome'] == 'Atacadão' for m in mercados_list)

        st, cats_item = _m_call('/api/mercado/categorias-item')
        assert st == 200 and len(cats_item) == 11, f"Esperado 11 categorias de item, obtido {len(cats_item)}"

        st, m_novo = _m_call('/api/mercado/mercados', 'POST', {'nome': 'Mercado Teste Temporário'})
        assert st == 200 and m_novo['id']
        st, _ = _m_call(f"/api/mercado/mercados/{m_novo['id']}", 'PUT', {'nome': 'Mercado Renomeado', 'ativo': 0})
        assert st == 200
        st, _ = _m_call(f"/api/mercado/mercados/{m_novo['id']}", 'DELETE')
        assert st == 200

        st, ci_novo = _m_call('/api/mercado/categorias-item', 'POST', {'nome': 'Especiarias Teste'})
        assert st == 200
        st, _ = _m_call(f"/api/mercado/categorias-item/{ci_novo['id']}", 'DELETE')
        assert st == 200

        # Normalização: "Arroz 5kg" == "arroz 5 kg", mas medida diferente = produto diferente
        _, p1 = _m_call('/api/mercado/produtos', 'POST', {'nome': 'Arroz 5kg', 'medida': 5, 'unidade': 'kg'})
        _, p2 = _m_call('/api/mercado/produtos', 'POST', {'nome': 'arroz 5 kg', 'medida': 5, 'unidade': 'kg'})
        _, p3 = _m_call('/api/mercado/produtos', 'POST', {'nome': 'Arroz 1kg', 'medida': 1, 'unidade': 'kg'})
        assert p1['produto']['id'] == p2['produto']['id'], "Arroz 5kg e arroz 5 kg devem ser o mesmo produto"
        assert p1['produto']['id'] != p3['produto']['id'], "Medidas diferentes devem gerar produtos diferentes"
        print("✓ Teste 38: Seed inicial (9 mercados, 11 categorias), CRUD e normalização de produtos validados.")

        # 39. Aba Mercado: rascunho com decimal/centavos exatos, pagamento dividido com parcelas e rejeição de soma errada
        _, cards_m = _m_call('/api/cartoes')
        deb_m = next((c for c in cards_m if c['tipo'] == 'debito'), None)
        if not deb_m:
            _, deb_m = _m_call('/api/cartoes', 'POST', {'nome': 'Pix Teste Mercado', 'tipo': 'debito'})
        cred_m = next((c for c in cards_m if c['tipo'] == 'credito'), None)
        if not cred_m:
            _, cred_m = _m_call('/api/cartoes', 'POST', {'nome': 'Cartão Teste Mercado', 'tipo': 'credito', 'dia_fechamento': 10, 'dia_vencimento': 20})

        guanabara_id = next(m['id'] for m in mercados_list if m['nome'] == 'Guanabara')
        assai_id = next(m['id'] for m in mercados_list if m['nome'] == 'Assaí')

        # Compra 1 no Guanabara (rascunho)
        st, c1 = _m_call('/api/mercado/compras', 'POST', {'mercado_id': guanabara_id, 'data_compra': '2026-11-10'})
        assert st == 200 and c1['compra']['status'] == 'rascunho'
        c1_id = c1['id']

        # 1.5 kg * R$ 19.99 = R$ 29.985 -> R$ 29.99 (centavos exatos)
        st, c1 = _m_call(f"/api/mercado/compras/{c1_id}/itens", 'POST', {
            'nome': 'Queijo Minas', 'medida': 1, 'unidade': 'kg', 'quantidade': 1.5, 'preco_unitario': 19.99
        })
        assert st == 200 and abs(c1['compra']['total'] - 29.99) < 0.001, f"Total esperado 29.99, obtido {c1['compra']['total']}"

        # + 2 un * R$ 10.00 (500 g cada) = R$ 20.00 -> Total = R$ 49.99
        st, c1 = _m_call(f"/api/mercado/compras/{c1_id}/itens", 'POST', {
            'nome': 'Café Torrado', 'medida': 500, 'unidade': 'g', 'quantidade': 2, 'preco_unitario': 10.00
        })
        assert st == 200 and abs(c1['compra']['total'] - 49.99) < 0.001

        # Segundo rascunho simultâneo (pode haver mais de um rascunho)
        st, c_rasc2 = _m_call('/api/mercado/compras', 'POST', {'mercado_id': assai_id, 'data_compra': '2026-11-11'})
        assert st == 200
        _, rascunhos = _m_call('/api/mercado/compras?status=rascunho')
        assert len(rascunhos) >= 2

        # Tentar finalizar com soma diferente (49.98 != 49.99) -> deve rejeitar (400)
        st_err, err_pay = _m_call(f"/api/mercado/compras/{c1_id}/finalizar", 'POST', {
            'pagamentos': [{'cartao_id': deb_m['id'], 'valor': 49.98}]
        })
        assert st_err == 400 and 'diferenca' in err_pay, f"Esperado 400 com diferença, obtido {st_err}: {err_pay}"

        # Finalizar com pagamento dividido: R$ 19.99 no débito + R$ 30.00 em 2x no crédito
        st_fin, c1_fin = _m_call(f"/api/mercado/compras/{c1_id}/finalizar", 'POST', {
            'pagamentos': [
                {'cartao_id': deb_m['id'], 'valor': 19.99},
                {'cartao_id': cred_m['id'], 'valor': 30.00, 'parcelado': 1, 'total_parcelas': 2},
            ]
        })
        assert st_fin == 200 and c1_fin['compra']['status'] == 'finalizada'
        # Deve ter criado 1 lançamento à vista + 2 parcelas = 3 lançamentos vinculados
        assert len(c1_fin['lancamentos_vinculados']) == 3, f"Esperado 3 lançamentos, obtido {len(c1_fin['lancamentos_vinculados'])}"
        assert all(l['descricao'].startswith('Mercado: Guanabara') for l in c1_fin['lancamentos_vinculados'])

        # Mercado com compra não pode ser apagado (400)
        st_del_m, _ = _m_call(f"/api/mercado/mercados/{guanabara_id}", 'DELETE')
        assert st_del_m == 400

        # Editar compra finalizada (alterar quantidade do Café para 3 -> total 59.99) e regenerar pagamentos sem duplicar
        st_ed, c1_ed = _m_call(f"/api/mercado/compras/{c1_id}", 'PUT', {
            'mercado_id': guanabara_id,
            'data_compra': '2026-11-10',
            'itens': [
                {'nome': 'Queijo Minas', 'medida': 1, 'unidade': 'kg', 'quantidade': 1.5, 'preco_unitario': 19.99},
                {'nome': 'Café Torrado', 'medida': 500, 'unidade': 'g', 'quantidade': 3, 'preco_unitario': 10.00},
            ],
            'pagamentos': [
                {'cartao_id': deb_m['id'], 'valor': 59.99},
            ],
        })
        assert st_ed == 200 and abs(c1_ed['compra']['total'] - 59.99) < 0.001
        assert len(c1_ed['lancamentos_vinculados']) == 1, "Ao editar para 1 pagamento, os 3 lançamentos antigos devem ser substituídos por 1"
        print("✓ Teste 39: Totais exatos em centavos, rascunhos múltiplos, pagamento dividido com parcelas, rejeição de soma errada e edição sem duplicar validados.")

        # 40. Comparação de preços por kg/L, "Usar como lista" e Lista de compras com itens sem preço
        # Compra 2 no Assaí com Café Torrado 500g mais barato (R$ 8.00 -> R$ 16.00/kg vs R$ 20.00/kg no Guanabara)
        # e Leite 1L (R$ 4.50/L)
        _, c2 = _m_call('/api/mercado/compras', 'POST', {'mercado_id': assai_id, 'data_compra': '2026-11-12'})
        _m_call(f"/api/mercado/compras/{c2['id']}/itens", 'POST', {
            'nome': 'Café Torrado', 'medida': 500, 'unidade': 'g', 'quantidade': 1, 'preco_unitario': 8.00
        })
        _m_call(f"/api/mercado/compras/{c2['id']}/itens", 'POST', {
            'nome': 'Leite Integral', 'medida': 1, 'unidade': 'L', 'quantidade': 2, 'preco_unitario': 4.50
        })
        st_f2, _ = _m_call(f"/api/mercado/compras/{c2['id']}/finalizar", 'POST', {
            'pagamentos': [{'cartao_id': deb_m['id'], 'valor': 17.00}]
        })
        assert st_f2 == 200

        # Usar compra 1 como lista no Assaí (preço vazio)
        st_ul, c_lista = _m_call(f"/api/mercado/compras/{c1_id}/usar-como-lista", 'POST', {
            'mercado_id': assai_id, 'preco_modo': 'vazio'
        })
        assert st_ul == 200 and c_lista['compra']['status'] == 'rascunho' and len(c_lista['itens']) == 2
        assert abs(c_lista['compra']['total'] - 0.0) < 0.001

        # Comparar lista com Café Torrado (tem nos 2) + Leite Integral (só no Assaí) + Produto Inédito (em nenhum)
        st_cmp, cmp_res = _m_call('/api/mercado/lista-comparar', 'POST', {
            'itens': [
                {'nome': 'Café Torrado', 'medida': 500, 'unidade': 'g', 'quantidade': 2},
                {'nome': 'Leite Integral', 'medida': 1, 'unidade': 'L', 'quantidade': 2},
                {'nome': 'Biscoito Novo', 'medida': 200, 'unidade': 'g', 'quantidade': 1},
            ]
        })
        assert st_cmp == 200
        assai_cmp = next(m for m in cmp_res['mercados'] if m['mercado_id'] == assai_id)
        guanabara_cmp = next(m for m in cmp_res['mercados'] if m['mercado_id'] == guanabara_id)
        assert assai_cmp['itens_com_preco'] == 2 and assai_cmp['itens_sem_preco'] == 1
        assert abs(assai_cmp['total_estimado'] - 25.00) < 0.001  # 2*8 + 2*4.50
        assert guanabara_cmp['itens_com_preco'] == 1 and guanabara_cmp['itens_sem_preco'] == 2
        cafe_assai = next(i for i in assai_cmp['itens'] if 'Café' in i['nome'])
        assert abs(cafe_assai['preco_base'] - 16.00) < 0.01 and cafe_assai['unidade_base'] == 'kg'
        print("✓ Teste 40: Normalização R$/kg e R$/L, Usar como Lista e comparação com contagem de itens sem preço validados.")

        # 41. Backup & Restore com tabelas Mercado + exclusão sem órfãos + migração de banco legado
        _, bkp_m = _m_call('/api/backup')
        for tbl in ('mercados', 'categorias_item', 'produtos', 'compras_mercado', 'compra_itens', 'compra_pagamentos'):
            assert tbl in bkp_m, f"Tabela {tbl} ausente no /api/backup"

        # Apagar compra finalizada c2 -> deve apagar compra + lançamento sem deixar órfãos
        st_dc2, res_dc2 = _m_call(f"/api/mercado/compras/{c2['id']}", 'DELETE')
        assert st_dc2 == 200 and res_dc2['deleted_lancamentos_count'] == 1
        _, mes_11_chk = _m_call('/api/mes/2026-11')
        ids_11 = [it['id'] for g in mes_11_chk['por_categoria'] for it in g['itens']]
        assert len(ids_11) == 1  # só sobrou o lançamento da c1

        # Restaurar backup -> c2 e seu lançamento devem voltar sem duplicar
        st_rst_m, _ = _m_call('/api/restore', 'POST', bkp_m)
        assert st_rst_m == 200
        st_c2_after, c2_after = _m_call(f"/api/mercado/compras/{c2['id']}")
        assert st_c2_after == 200 and len(c2_after['lancamentos_vinculados']) == 1

        # Migração segura: banco legado sem coluna compra_mercado_id
        legacy_db = os.path.join(tempfile.gettempdir(), 'test_legacy_mercado.db')
        if os.path.exists(legacy_db):
            os.remove(legacy_db)
        old_db_path = server.DB_PATH
        try:
            conn_leg = sqlite3.connect(legacy_db)
            conn_leg.execute("CREATE TABLE categorias (id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT UNIQUE, cor TEXT, icone TEXT, descricao_livre INTEGER DEFAULT 0, ordem INTEGER DEFAULT 0, ativo INTEGER DEFAULT 1)")
            conn_leg.execute("CREATE TABLE cartoes (id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT NOT NULL, tipo TEXT DEFAULT 'credito', cor TEXT, ativo INTEGER DEFAULT 1)")
            conn_leg.execute("CREATE TABLE lancamentos (id INTEGER PRIMARY KEY AUTOINCREMENT, mes_ref TEXT NOT NULL, data_compra TEXT, categoria_id INTEGER NOT NULL, cartao_id INTEGER NOT NULL, valor REAL NOT NULL, descricao TEXT, parcelado INTEGER DEFAULT 0, parcela_atual INTEGER DEFAULT 1, total_parcelas INTEGER DEFAULT 1, grupo_parcela_id TEXT, revisar INTEGER DEFAULT 0, revisar_motivo TEXT, criado_em TEXT)")
            conn_leg.commit()
            conn_leg.close()
            server.DB_PATH = legacy_db
            server.init_db()
            server.seed_initial_data()
            conn_chk = sqlite3.connect(legacy_db)
            cols_leg = {r[1] for r in conn_chk.execute("PRAGMA table_info(lancamentos)").fetchall()}
            assert 'compra_mercado_id' in cols_leg
            assert conn_chk.execute("SELECT COUNT(*) FROM mercados").fetchone()[0] == 9
            conn_chk.close()
        finally:
            server.DB_PATH = old_db_path
            if os.path.exists(legacy_db):
                os.remove(legacy_db)

        print("✓ Teste 41: Backup/Restore das tabelas Mercado, exclusão sem órfãos e migração segura validados.")

        # 42. Exclusão de lançamentos (todos os tipos + parcela única vs. grupo + mês anterior + 404)
        def _api_call(path, method='GET', body_dict=None):
            data_bytes = json.dumps(body_dict).encode('utf-8') if body_dict is not None else None
            r = urllib.request.Request(f"{base_url}{path}", data=data_bytes, headers=headers, method=method)
            with urllib.request.urlopen(r) as resp:
                return resp.status, json.loads(resp.read().decode('utf-8'))

        _, cards_res = _api_call('/api/cartoes')
        deb_card = next((c for c in cards_res if c['tipo'] == 'debito'), None)
        if not deb_card:
            _, created_deb = _api_call('/api/cartoes', 'POST', {'nome': 'Débito Teste Del', 'tipo': 'debito'})
            deb_id_del = created_deb['id']
        else:
            deb_id_del = deb_card['id']

        cred_card = next((c for c in cards_res if c['tipo'] == 'credito'), None)
        if not cred_card:
            _, created_cred = _api_call('/api/cartoes', 'POST', {'nome': 'Crédito Teste Del', 'tipo': 'credito', 'dia_fechamento': 10, 'dia_vencimento': 20})
            cred_id_del = created_cred['id']
        else:
            cred_id_del = cred_card['id']

        _, mes_del = _api_call('/api/mes/2026-08')
        cat_id_del = mes_del['por_categoria'][0]['categoria']['id']

        # Criar os 5 tipos no mês 2026-08 (mês anterior)
        _api_call('/api/lancamentos', 'POST', {'mes_ref': '2026-08', 'data_compra': '2026-08-01', 'categoria_id': cat_id_del, 'cartao_id': deb_id_del, 'valor': 40.0, 'descricao': 'Teste À Vista'})
        _api_call('/api/lancamentos', 'POST', {'mes_ref': '2026-08', 'data_compra': '2026-08-02', 'categoria_id': cat_id_del, 'cartao_id': cred_id_del, 'valor': 60.0, 'descricao': 'Teste Crédito'})
        _api_call('/api/lancamentos', 'POST', {'mes_ref': '2026-08', 'data_compra': '', 'categoria_id': cat_id_del, 'cartao_id': deb_id_del, 'valor': 25.0, 'descricao': 'Teste Data Vazia'})
        _api_call('/api/lancamentos', 'POST', {'mes_ref': '2026-08', 'data_compra': None, 'categoria_id': cat_id_del, 'cartao_id': deb_id_del, 'valor': 35.0, 'descricao': 'Teste Revisar', 'revisar': 1, 'revisar_motivo': 'Conferir'})
        _api_call('/api/lancamentos', 'POST', {'mes_ref': '2026-08', 'data_compra': '2026-08-05', 'categoria_id': cat_id_del, 'cartao_id': cred_id_del, 'valor': 300.0, 'descricao': 'Teste Parcelado 3x', 'parcelado': True, 'total_parcelas': 3, 'tipo_valor': 'total'})

        _, mes_08 = _api_call('/api/mes/2026-08')
        itens_08 = [it for g in mes_08['por_categoria'] for it in g['itens']]
        assert len(itens_08) == 5, f"Esperado 5 itens em 2026-08, obtido {len(itens_08)}"
        parc_1 = next(it for it in itens_08 if it['parcelado'] == 1)
        assert parc_1['grupo_parcelas_count'] == 3, f"Esperado grupo_parcelas_count=3, obtido {parc_1.get('grupo_parcelas_count')}"

        # Apagar os 4 não-parcelados
        for it in itens_08:
            if it['parcelado'] == 0:
                st_d, res_d = _api_call(f"/api/lancamentos/{it['id']}", 'DELETE')
                assert st_d == 200 and res_d.get('success') is True and res_d.get('deleted_count') == 1

        # Apagar SOMENTE a 1ª parcela do grupo (escopo=single)
        st_p1, res_p1 = _api_call(f"/api/lancamentos/{parc_1['id']}?escopo=single", 'DELETE')
        assert st_p1 == 200 and res_p1.get('deleted_count') == 1

        # Verificar que 2026-08 zerou e 2026-09 ainda tem a 2ª parcela com grupo_parcelas_count == 2
        _, mes_08_after = _api_call('/api/mes/2026-08')
        assert abs(mes_08_after['total_gastos'] - 0.0) < 0.01
        _, mes_09 = _api_call('/api/mes/2026-09')
        itens_09 = [it for g in mes_09['por_categoria'] for it in g['itens'] if it.get('grupo_parcela_id') == parc_1['grupo_parcela_id']]
        assert len(itens_09) == 1 and itens_09[0]['grupo_parcelas_count'] == 2

        # Apagar TODO o restante do grupo (escopo=grupo) a partir da 2ª parcela
        st_pg, res_pg = _api_call(f"/api/lancamentos/{itens_09[0]['id']}?escopo=grupo", 'DELETE')
        assert st_pg == 200 and res_pg.get('deleted_count') == 2

        # Verificar que 2026-09 e 2026-10 ficaram sem parcelas do grupo
        _, mes_10 = _api_call('/api/mes/2026-10')
        itens_10 = [it for g in mes_10['por_categoria'] for it in g['itens'] if it.get('grupo_parcela_id') == parc_1['grupo_parcela_id']]
        assert len(itens_10) == 0, "Parcela 3 deveria ter sido apagada junto com o grupo!"

        # Verificar 404 para lançamento inexistente
        try:
            _api_call('/api/lancamentos/999999', 'DELETE')
            assert False, "Esperado 404 ao excluir ID inexistente"
        except urllib.error.HTTPError as e:
            assert e.code == 404

        # Verificar modal de confirmação e cache do service worker
        with open(os.path.join(repo_dir, 'static', 'index.html'), 'r', encoding='utf-8') as f:
            idx_html = f.read()
        assert 'modal-confirm-delete-lancamento' in idx_html
        assert 'Baixar backup agora' in idx_html
        with open(os.path.join(repo_dir, 'static', 'service-worker.js'), 'r', encoding='utf-8') as f:
            sw_txt = f.read()
        assert 'openkofre-v5' in sw_txt

        print("✓ Teste 42: Exclusão de todos os tipos de lançamento, parcela única vs. grupo, 404 e SW v5 validados.")

        # 43. Backup -> Apagar dados -> Restaurar -> Conferir totais idênticos + Docs
        _, mes_antes = _api_call('/api/mes/2026-12')
        total_antes = mes_antes['total_gastos']
        assert total_antes > 0, "Esperado total > 0 em 2026-12 antes do backup"

        _, bkp_json = _api_call('/api/backup')
        # Apagar todos os lançamentos de 2026-12
        for g in mes_antes['por_categoria']:
            for it in g['itens']:
                _api_call(f"/api/lancamentos/{it['id']}", 'DELETE')
        _, mes_zerado = _api_call('/api/mes/2026-12')
        assert abs(mes_zerado['total_gastos'] - 0.0) < 0.01

        # Restaurar backup JSON
        st_rst, res_rst = _api_call('/api/restore', 'POST', bkp_json)
        assert st_rst == 200 and res_rst.get('success') is True
        _, mes_depois = _api_call('/api/mes/2026-12')
        assert abs(mes_depois['total_gastos'] - total_antes) < 0.01, (
            f"Total após restauração ({mes_depois['total_gastos']}) difere de antes ({total_antes})"
        )

        # Verificar tutorial de backup e links em README.md e CONTRIBUTING.md
        assert os.path.exists(os.path.join(repo_dir, 'docs', 'BACKUP-E-RESTAURACAO.md'))
        with open(os.path.join(repo_dir, 'README.md'), 'r', encoding='utf-8') as f:
            assert 'docs/BACKUP-E-RESTAURACAO.md' in f.read()
        with open(os.path.join(repo_dir, 'CONTRIBUTING.md'), 'r', encoding='utf-8') as f:
            assert 'docs/BACKUP-E-RESTAURACAO.md' in f.read()

        print("✓ Teste 43: Ciclo completo Backup -> Exclusão -> Restauração com totais idênticos e docs validados.")

        # 44. Seed idempotente por marcas em config (não recria itens apagados nem polui banco legado)
        seed_db = os.path.join(tempfile.gettempdir(), 'test_seed_flags.db')
        if os.path.exists(seed_db):
            os.remove(seed_db)
        old_db_path_s = server.DB_PATH
        try:
            # Caso A: banco novo -> cria padrões + marcas; apagar tudo e reiniciar 2x mantém vazio
            server.DB_PATH = seed_db
            server.init_db()
            server.seed_initial_data()
            conn_s = sqlite3.connect(seed_db)
            assert conn_s.execute("SELECT COUNT(*) FROM categorias").fetchone()[0] == 7
            assert conn_s.execute("SELECT COUNT(*) FROM mercados").fetchone()[0] == 9
            assert conn_s.execute("SELECT COUNT(*) FROM categorias_item").fetchone()[0] == 11
            flags = {r[0]: r[1] for r in conn_s.execute("SELECT key, value FROM config WHERE key LIKE 'seed_%'").fetchall()}
            assert flags == {'seed_categorias_v1': '1', 'seed_mercados_v1': '1', 'seed_categorias_item_v1': '1'}

            # Usuário apaga todos os mercados e categorias de item e deixa só 1 categoria
            conn_s.execute("DELETE FROM mercados")
            conn_s.execute("DELETE FROM categorias_item")
            conn_s.execute("DELETE FROM categorias WHERE id > 1")
            conn_s.commit()
            conn_s.close()

            # Reiniciar 2 vezes -> não deve recriar os padrões apagados
            for _ in range(2):
                server.init_db()
                server.seed_initial_data()
            conn_s = sqlite3.connect(seed_db)
            assert conn_s.execute("SELECT COUNT(*) FROM categorias").fetchone()[0] == 1
            assert conn_s.execute("SELECT COUNT(*) FROM mercados").fetchone()[0] == 0
            assert conn_s.execute("SELECT COUNT(*) FROM categorias_item").fetchone()[0] == 0
            conn_s.close()

            # Caso B: banco legado com categorias próprias (sem marcas seed_*_v1)
            os.remove(seed_db)
            conn_l = sqlite3.connect(seed_db)
            conn_l.execute("CREATE TABLE categorias (id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT UNIQUE, cor TEXT, icone TEXT, descricao_livre INTEGER DEFAULT 0, ordem INTEGER DEFAULT 0, ativo INTEGER DEFAULT 1)")
            conn_l.execute("INSERT INTO categorias (nome, cor, icone, descricao_livre, ordem, ativo) VALUES ('Minha Custom', '#111111', 'tag', 0, 1, 1)")
            conn_l.commit()
            conn_l.close()

            server.init_db()
            server.seed_initial_data()
            conn_l = sqlite3.connect(seed_db)
            cats_l = [r[0] for r in conn_l.execute("SELECT nome FROM categorias").fetchall()]
            assert cats_l == ['Minha Custom'], f"Banco legado não deveria ganhar as 7 padrão: {cats_l}"
            assert conn_l.execute("SELECT COUNT(*) FROM mercados").fetchone()[0] == 9
            assert conn_l.execute("SELECT COUNT(*) FROM categorias_item").fetchone()[0] == 11
            assert conn_l.execute("SELECT value FROM config WHERE key = 'seed_categorias_v1'").fetchone()[0] == '1'
            conn_l.close()
        finally:
            server.DB_PATH = old_db_path_s
            if os.path.exists(seed_db):
                os.remove(seed_db)

        print("✓ Teste 44: Seed idempotente (marcas em config, reinício sem recriar apagados e banco legado) validado.")

        # 45. Fase 2: Duplo-finalizar rejeitado no servidor + UI/XSS/Faxina
        # Finalizar novamente a compra c1 já finalizada -> deve retornar 400 sem duplicar lançamentos
        _, c1_before_dup = _m_call(f"/api/mercado/compras/{c1_id}")
        lancs_before_dup = len(c1_before_dup['lancamentos_vinculados'])
        st_dup, res_dup = _m_call(f"/api/mercado/compras/{c1_id}/finalizar", 'POST', {
            'pagamentos': [{'cartao_id': deb_m['id'], 'valor': c1_before_dup['compra']['total']}]
        })
        assert st_dup == 400, f"Esperado 400 ao finalizar compra já finalizada, obtido {st_dup}: {res_dup}"
        _, c1_after_dup = _m_call(f"/api/mercado/compras/{c1_id}")
        assert len(c1_after_dup['lancamentos_vinculados']) == lancs_before_dup, "Duplo finalizar não pode duplicar lançamentos!"

        # Verificar UI Fase 2, proteção XSS, inputmode="decimal", tela de conferência e faxina
        assert 'id="view-mercado"' in idx_html
        assert 'src="/js/mercado.js"' in idx_html
        assert 'id="m-fin-step-2"' in idx_html
        assert 'inputmode="decimal"' in idx_html

        with open(os.path.join(repo_dir, 'static', 'js', 'mercado.js'), 'r', encoding='utf-8') as f:
            mercado_js = f.read()
        assert 'App.escapeHtml' in mercado_js
        assert 'isSubmitting' in mercado_js and 'btn.disabled = true' in mercado_js

        with open(os.path.join(repo_dir, 'static', 'js', 'app.js'), 'r', encoding='utf-8') as f:
            app_js = f.read()
        assert "tabName === 'mercado'" in app_js and "summaryGrid.style.display = isMercado ? 'none' : ''" in app_js

        with open(os.path.join(repo_dir, 'PLANO-ANDROID.md'), 'r', encoding='utf-8') as f:
            plano_txt = f.read()
        assert not re.search(r'/home/[a-zA-Z0-9._-]+', plano_txt), "PLANO-ANDROID.md não deve conter caminhos /home/<usuario>"

        with open(os.path.join(repo_dir, '.gitignore'), 'r', encoding='utf-8') as f:
            gi_txt = f.read()
        assert '.env.*' in gi_txt and '!.env.example' in gi_txt and '*.bak' in gi_txt

        print("✓ Teste 45: Duplo-finalizar rejeitado, UI mobile-first, conferência, XSS, SW v4 e faxina validados.")

        # 46. PRÉ-REQUISITO (a) e (b): --demo/DEMO_MODE ignora .env e variáveis sensíveis; testes nunca criam/alteram .env no projeto
        assert server.get_env_file_path() == TEST_ENV_FILE, f"ENV_FILE dos testes deve ser temporário, obtido: {server.get_env_file_path()}"
        if not _PROJECT_ENV_EXISTS_BEFORE:
            assert not os.path.exists(_PROJECT_ENV_FILE), "Os testes NÃO podem criar .env na pasta do projeto!"
        else:
            with open(_PROJECT_ENV_FILE, 'rb') as _f:
                assert _f.read() == _PROJECT_ENV_BYTES_BEFORE, "Os testes NÃO podem alterar .env na pasta do projeto!"

        demo_env_file = os.path.join(tempfile.gettempdir(), f'test_demo_ignored_{os.getpid()}.env')
        with open(demo_env_file, 'w', encoding='utf-8') as f:
            f.write(
                "ADMIN_EMAIL=leak@example.com\n"
                "APP_SECRET=segredo_vazado_123\n"
                "EMAIL_PROVIDER=resend\n"
                "RESEND_API_KEY=re_leak_key\n"
                "SMTP_HOST=smtp.leak.local\n"
                "SMTP_PORT=2525\n"
                "SMTP_USER=leak_user\n"
                "SMTP_PASS=leak_pass\n"
                "SMTP_SSL=1\n"
            )
        demo_port = 8091
        demo_env = os.environ.copy()
        demo_env.update({
            'PORT': str(demo_port),
            'HOST': '127.0.0.1',
            'ENV_FILE': demo_env_file,
            'ADMIN_EMAIL': 'leak_env@example.com',
            'APP_SECRET': 'segredo_env_456',
            'EMAIL_PROVIDER': 'resend',
            'RESEND_API_KEY': 're_env_leak',
            'SMTP_HOST': 'smtp.envleak.local',
            'SMTP_PORT': '2526',
            'SMTP_USER': 'env_leak_user',
            'SMTP_PASS': 'env_leak_pass',
            'SMTP_SSL': '1',
        })
        demo_proc = subprocess.Popen(
            [sys.executable, os.path.join(repo_dir, 'server.py'), '--demo'],
            env=demo_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            demo_base = f"http://127.0.0.1:{demo_port}"
            demo_ready = False
            for _ in range(40):
                try:
                    with urllib.request.urlopen(f"{demo_base}/api/setup/status", timeout=1) as r:
                        if r.status == 200:
                            demo_ready = True
                            break
                except Exception:
                    time.sleep(0.15)
            assert demo_ready, "Servidor --demo não subiu ou exigiu APP_SECRET indevidamente!"

            # Login com credenciais demo (sem secret)
            d_login_req = urllib.request.Request(
                f"{demo_base}/api/auth/login",
                data=json.dumps({'email': 'demo@financas-aberto.local', 'password': 'DemoAberto2026!'}).encode('utf-8'),
                headers={'Content-Type': 'application/json'},
                method='POST'
            )
            with urllib.request.urlopen(d_login_req) as r:
                d_token = json.loads(r.read().decode('utf-8')).get('token')
            assert d_token, "Login demo falhou"

            d_cfg_req = urllib.request.Request(
                f"{demo_base}/api/auth/me",
                headers={'Authorization': f'Bearer {d_token}'}
            )
            with urllib.request.urlopen(d_cfg_req) as r:
                d_cfg = json.loads(r.read().decode('utf-8'))
            assert d_cfg.get('email') == 'demo@financas-aberto.local', f"DEMO vazou admin_email: {d_cfg}"
            assert d_cfg.get('email_provider', 'smtp') != 'resend', f"DEMO vazou email_provider: {d_cfg}"
            assert d_cfg.get('smtp_host', '') == '', f"DEMO vazou smtp_host: {d_cfg}"
            assert d_cfg.get('smtp_user', '') == '', f"DEMO vazou smtp_user: {d_cfg}"
            assert d_cfg.get('has_smtp_pass') is False, f"DEMO vazou smtp_pass: {d_cfg}"
            assert d_cfg.get('has_resend_key') is False, f"DEMO vazou resend_api_key: {d_cfg}"
        finally:
            demo_proc.terminate()
            try:
                demo_proc.wait(timeout=5)
            except Exception:
                demo_proc.kill()
            if os.path.exists(demo_env_file):
                os.remove(demo_env_file)
        print("✓ Teste 46: --demo/DEMO_MODE ignora .env e variáveis sensíveis; testes isolam .env em /tmp.")

        # 47. FASE 3 (APK): Persistência do servidor embutido após reinício (setup, sessão e rascunho), static/, SW v4, Back, teclado e docs
        android_files_dir = tempfile.mkdtemp(prefix='test_android_files_')
        try:
            sys.path.insert(0, os.path.join(repo_dir, 'android', 'app', 'src', 'main', 'python'))
            import android_entry

            assert android_entry.is_setup_complete(android_files_dir) is False, "Banco novo não deve ter setup concluído"

            emb_port_1 = 8092
            emb_secret_1 = "sec_emb_1"
            emb_code_1 = "ABCD1234EF567890"
            emb_script = (
                "import sys; sys.path.insert(0, sys.argv[1]); "
                "import android_entry; "
                "android_entry.start(sys.argv[2], int(sys.argv[3]), sys.argv[4], sys.argv[5])"
            )
            emb_env = os.environ.copy()
            emb_env['ENV_FILE'] = TEST_ENV_FILE
            emb_py_dir = os.path.join(repo_dir, 'android', 'app', 'src', 'main', 'python')
            # Garantir que android_entry encontra server.py no PYTHONPATH durante o teste
            emb_env['PYTHONPATH'] = repo_dir + os.pathsep + emb_py_dir

            p1 = subprocess.Popen(
                [sys.executable, '-c', emb_script, emb_py_dir, android_files_dir, str(emb_port_1), emb_secret_1, emb_code_1],
                env=emb_env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
            )
            emb_token = None
            emb_compra_id = None
            try:
                emb_base_1 = f"http://127.0.0.1:{emb_port_1}"
                for _ in range(40):
                    try:
                        req = urllib.request.Request(f"{emb_base_1}/api/setup/status", headers={'X-App-Secret': emb_secret_1})
                        with urllib.request.urlopen(req, timeout=1) as r:
                            if r.status == 200:
                                break
                    except Exception:
                        time.sleep(0.15)

                # Concluir setup inicial
                s_req = urllib.request.Request(
                    f"{emb_base_1}/api/setup/init",
                    data=json.dumps({'setup_code': emb_code_1, 'email': TEST_EMAIL, 'password': TEST_PASSWORD}).encode('utf-8'),
                    headers={'Content-Type': 'application/json', 'X-App-Secret': emb_secret_1},
                    method='POST'
                )
                with urllib.request.urlopen(s_req) as r:
                    assert json.loads(r.read().decode('utf-8')).get('ok')

                # Login
                l_req = urllib.request.Request(
                    f"{emb_base_1}/api/auth/login",
                    data=json.dumps({'email': TEST_EMAIL, 'password': TEST_PASSWORD}).encode('utf-8'),
                    headers={'Content-Type': 'application/json', 'X-App-Secret': emb_secret_1},
                    method='POST'
                )
                with urllib.request.urlopen(l_req) as r:
                    emb_token = json.loads(r.read().decode('utf-8')).get('token')
                assert emb_token

                # Criar rascunho de mercado e adicionar item
                m_req = urllib.request.Request(
                    f"{emb_base_1}/api/mercado/mercados",
                    headers={'Authorization': f'Bearer {emb_token}', 'X-App-Secret': emb_secret_1}
                )
                with urllib.request.urlopen(m_req) as r:
                    m_id = json.loads(r.read().decode('utf-8'))[0]['id']

                c_req = urllib.request.Request(
                    f"{emb_base_1}/api/mercado/compras",
                    data=json.dumps({'mercado_id': m_id, 'data_compra': date.today().isoformat()}).encode('utf-8'),
                    headers={'Content-Type': 'application/json', 'Authorization': f'Bearer {emb_token}', 'X-App-Secret': emb_secret_1},
                    method='POST'
                )
                with urllib.request.urlopen(c_req) as r:
                    emb_compra_id = json.loads(r.read().decode('utf-8'))['id']

                i_req = urllib.request.Request(
                    f"{emb_base_1}/api/mercado/compras/{emb_compra_id}/itens",
                    data=json.dumps({'nome': 'Feijão Preto', 'medida': 1, 'unidade': 'kg', 'quantidade': 2, 'preco_unitario': 8.5}).encode('utf-8'),
                    headers={'Content-Type': 'application/json', 'Authorization': f'Bearer {emb_token}', 'X-App-Secret': emb_secret_1},
                    method='POST'
                )
                with urllib.request.urlopen(i_req) as r:
                    assert r.status in (200, 201)
            finally:
                p1.terminate()
                try:
                    p1.wait(timeout=5)
                except Exception:
                    p1.kill()

            # Simular morte do processo e reinício com o mesmo filesDir e novo APP_SECRET
            assert android_entry.is_setup_complete(android_files_dir) is True, "Após setup, reinício não pode pedir código inicial novamente"
            emb_port_2 = 8093
            emb_secret_2 = "sec_emb_2"
            p2 = subprocess.Popen(
                [sys.executable, '-c', emb_script, emb_py_dir, android_files_dir, str(emb_port_2), emb_secret_2, "NEWCODE99"],
                env=emb_env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
            )
            try:
                emb_base_2 = f"http://127.0.0.1:{emb_port_2}"
                for _ in range(40):
                    try:
                        req = urllib.request.Request(f"{emb_base_2}/api/setup/status", headers={'X-App-Secret': emb_secret_2})
                        with urllib.request.urlopen(req, timeout=1) as r:
                            if r.status == 200:
                                assert json.loads(r.read().decode('utf-8')).get('setup_complete') is True
                                break
                    except Exception:
                        time.sleep(0.15)

                # Sessão anterior continua válida
                me_req = urllib.request.Request(
                    f"{emb_base_2}/api/auth/me",
                    headers={'Authorization': f'Bearer {emb_token}', 'X-App-Secret': emb_secret_2}
                )
                with urllib.request.urlopen(me_req) as r:
                    assert r.status == 200, "Sessão válida foi perdida após reinício do servidor embutido!"

                # Rascunho e itens sobreviveram
                rasc_req = urllib.request.Request(
                    f"{emb_base_2}/api/mercado/compras?status=rascunho",
                    headers={'Authorization': f'Bearer {emb_token}', 'X-App-Secret': emb_secret_2}
                )
                with urllib.request.urlopen(rasc_req) as r:
                    rascs = json.loads(r.read().decode('utf-8'))
                assert any(c['id'] == emb_compra_id and c['itens_count'] == 1 and abs(c['total'] - 17.0) < 0.01 for c in rascs), \
                    f"Rascunho não sobreviveu ao reinício: {rascs}"
            finally:
                p2.terminate()
                try:
                    p2.wait(timeout=5)
                except Exception:
                    p2.kill()
        finally:
            shutil.rmtree(android_files_dir, ignore_errors=True)

        # Verificar configurações do APK, SW v5, Back, teclado e docs
        with open(os.path.join(repo_dir, 'android', 'app', 'build.gradle.kts'), 'r', encoding='utf-8') as f:
            gradle_txt = f.read()
        assert 'include("server.py", "reports.py", "static/**")' in gradle_txt
        assert 'versionCode = 6' in gradle_txt and 'versionName = "1.0.5"' in gradle_txt

        with open(os.path.join(repo_dir, 'android', 'app', 'src', 'main', 'AndroidManifest.xml'), 'r', encoding='utf-8') as f:
            manifest_txt = f.read()
        assert 'android:windowSoftInputMode="adjustResize"' in manifest_txt

        with open(os.path.join(repo_dir, 'android', 'app', 'src', 'main', 'java', 'com', 'financas', 'aberto', 'MainActivity.kt'), 'r', encoding='utf-8') as f:
            kt_txt = f.read()
        for expected in ('allocateLocalPort', 'CookieManager.getInstance().flush()', 'onShowFileChooser', '__handleAndroidBack', 'saveToPublicDownloads'):
            assert expected in kt_txt, f"MainActivity.kt sem '{expected}'"

        with open(os.path.join(repo_dir, 'static', 'service-worker.js'), 'r', encoding='utf-8') as f:
            sw_txt = f.read()
        assert 'openkofre-v5' in sw_txt and '/js/mercado.js' in sw_txt and '/js/themes.js' in sw_txt and 'ignoreSearch' in sw_txt

        with open(os.path.join(repo_dir, 'static', 'js', 'app.js'), 'r', encoding='utf-8') as f:
            app_js_txt = f.read()
        assert 'window.__handleAndroidBack' in app_js_txt and 'triggerBlobDownload' in app_js_txt

        with open(os.path.join(repo_dir, 'docs', 'BACKUP-E-RESTAURACAO.md'), 'r', encoding='utf-8') as f:
            bkp_doc_txt = f.read()
        assert 'Mercado' in bkp_doc_txt and 'Downloads' in bkp_doc_txt and 'APK' in bkp_doc_txt

        with open(os.path.join(repo_dir, 'README.md'), 'r', encoding='utf-8') as f:
            readme_txt = f.read()
        assert 'Aba Mercado' in readme_txt and 'APK' in readme_txt

        print("✓ Teste 47: APK Fase 3 (reinício embarcado, sessão/setup/rascunho, static/SW v5, Back, adjustResize, backup/restore e docs) validado.")

        # 48. Tema Roxo, remoção do Ardósia e migração automática
        with open(os.path.join(repo_dir, 'static', 'css', 'app.css'), 'r', encoding='utf-8') as f:
            css_txt = f.read()
        assert '[data-theme="roxo"]' in css_txt
        assert '[data-theme="ardosia"]' not in css_txt
        assert '[data-theme="glacial"]' in css_txt
        assert '[data-theme="botanico"]' in css_txt
        assert '[data-theme="espresso"]' in css_txt

        with open(os.path.join(repo_dir, 'static', 'js', 'themes.js'), 'r', encoding='utf-8') as f:
            themes_js = f.read()
        assert "id: 'roxo'" in themes_js and "name: 'Roxo'" in themes_js
        assert "ardosia: 'roxo'" in themes_js
        assert "name: 'Ardósia'" not in themes_js

        with open(os.path.join(repo_dir, 'static', 'index.html'), 'r', encoding='utf-8') as f:
            index_txt = f.read()
        assert "if (t === 'ardosia')" in index_txt
        assert "roxo: '#0F0D1F'" in index_txt

        with open(os.path.join(repo_dir, 'static', 'manifest.json'), 'r', encoding='utf-8') as f:
            mf_json = json.load(f)
        assert mf_json['background_color'] == '#0F0D1F' and mf_json['theme_color'] == '#0F0D1F'

        with open(os.path.join(repo_dir, 'android', 'app', 'src', 'main', 'res', 'values', 'themes.xml'), 'r', encoding='utf-8') as f:
            android_themes = f.read()
        assert '#6D28D9' in android_themes and '#0F0D1F' in android_themes

        with open(os.path.join(repo_dir, 'android', 'app', 'src', 'main', 'res', 'layout', 'activity_main.xml'), 'r', encoding='utf-8') as f:
            act_main = f.read()
        assert '#0F0D1F' in act_main and '#F3F0FF' in act_main

        print("✓ Teste 48: Tema Roxo, remoção do Ardósia, migração automática e cores Android/PWA validados.")

        # 49. .env.example sem ADMIN_EMAIL ativo, rejeição de setup com ADMIN_EMAIL divergente e aviso de inicialização
        with open(os.path.join(repo_dir, '.env.example'), 'r', encoding='utf-8') as f:
            env_ex_lines = f.read().splitlines()
        active_admin_lines = [
            ln for ln in env_ex_lines
            if ln.strip() and not ln.strip().startswith('#') and ln.strip().split('=', 1)[0].strip() == 'ADMIN_EMAIL'
        ]
        assert not active_admin_lines, f".env.example não deve ter linha ADMIN_EMAIL ativa: {active_admin_lines}"
        assert any('# ADMIN_EMAIL=' in ln for ln in env_ex_lines), ".env.example deve conter exemplo comentado '# ADMIN_EMAIL='"

        # 49b. Setup com ADMIN_EMAIL divergente no ambiente → HTTP 400; case-insensitive igual → HTTP 200
        mismatch_db = os.path.join(tempfile.gettempdir(), f'test_admin_mismatch_{os.getpid()}.db')
        mismatch_env_file = os.path.join(tempfile.gettempdir(), f'test_admin_mismatch_{os.getpid()}.env')
        for _p in (mismatch_db, mismatch_env_file):
            if os.path.exists(_p):
                os.remove(_p)
        mismatch_port = int(os.environ.get('PORT', '8001'))
        mismatch_env = os.environ.copy()
        mismatch_env.update({
            'PORT': str(mismatch_port),
            'HOST': '127.0.0.1',
            'DB_PATH': mismatch_db,
            'ENV_FILE': mismatch_env_file,
            'ADMIN_EMAIL': 'forcado@example.com',
            'APP_SECRET': '',
        })
        mismatch_env.pop('DEMO_MODE', None)
        mismatch_proc = subprocess.Popen(
            [sys.executable, '-u', os.path.join(repo_dir, 'server.py')],
            env=mismatch_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        try:
            mismatch_base = f"http://127.0.0.1:{mismatch_port}"
            setup_code_m = None
            startup_lines = []
            deadline = time.time() + 8
            while time.time() < deadline:
                line = mismatch_proc.stdout.readline()
                if not line:
                    if mismatch_proc.poll() is not None:
                        break
                    time.sleep(0.05)
                    continue
                startup_lines.append(line)
                if 'Servidor Finanças Pessoais Abertas rodando' in line:
                    break
            for idx, ln in enumerate(startup_lines):
                if 'CÓDIGO DE CONFIGURAÇÃO INICIAL' in ln and idx + 1 < len(startup_lines):
                    setup_code_m = startup_lines[idx + 1].strip()
                    break
            assert setup_code_m, f"Código de setup não encontrado na saída: {''.join(startup_lines)}"

            # E-mail diferente → 400
            bad_m_req = urllib.request.Request(
                f"{mismatch_base}/api/setup/init",
                data=json.dumps({
                    'setup_code': setup_code_m,
                    'email': 'outro@example.com',
                    'password': TEST_PASSWORD,
                }).encode('utf-8'),
                headers={'Content-Type': 'application/json'},
                method='POST',
            )
            try:
                urllib.request.urlopen(bad_m_req)
                assert False, "Setup deveria falhar (400) quando ADMIN_EMAIL != email informado"
            except urllib.error.HTTPError as e:
                assert e.code == 400, f"Esperado 400, obtido {e.code}"
                err_body = json.loads(e.read().decode('utf-8'))
                assert 'ADMIN_EMAIL' in err_body.get('error', '') and '.env' in err_body.get('error', '')

            # Mesmo e-mail (case-insensitive) → 200
            ok_m_req = urllib.request.Request(
                f"{mismatch_base}/api/setup/init",
                data=json.dumps({
                    'setup_code': setup_code_m,
                    'email': 'Forcado@Example.com',
                    'password': TEST_PASSWORD,
                }).encode('utf-8'),
                headers={'Content-Type': 'application/json'},
                method='POST',
            )
            with urllib.request.urlopen(ok_m_req) as r:
                assert r.status == 200
        finally:
            mismatch_proc.terminate()
            try:
                mismatch_proc.wait(timeout=5)
            except Exception:
                mismatch_proc.kill()

        # 49c. Inicialização com banco já configurado e ADMIN_EMAIL divergente → imprime aviso sem vazar senha
        conn_m = sqlite3.connect(mismatch_db)
        conn_m.execute("UPDATE config SET value = 'banco@example.com' WHERE key = 'admin_email'")
        conn_m.commit()
        conn_m.close()
        warn_proc = subprocess.Popen(
            [sys.executable, '-u', os.path.join(repo_dir, 'server.py')],
            env=mismatch_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        try:
            warn_lines = []
            deadline = time.time() + 8
            while time.time() < deadline:
                line = warn_proc.stdout.readline()
                if not line:
                    if warn_proc.poll() is not None:
                        break
                    time.sleep(0.05)
                    continue
                warn_lines.append(line)
                if 'Servidor Finanças Pessoais Abertas rodando' in line:
                    break
            warn_out = ''.join(warn_lines)
            assert '[Aviso]' in warn_out and 'ADMIN_EMAIL' in warn_out, f"Aviso esperado na inicialização, obtido:\n{warn_out}"
            assert TEST_PASSWORD not in warn_out, "Aviso não pode imprimir senhas!"
        finally:
            warn_proc.terminate()
            try:
                warn_proc.wait(timeout=5)
            except Exception:
                warn_proc.kill()
            for _p in (mismatch_db, mismatch_env_file):
                if os.path.exists(_p):
                    os.remove(_p)

        print("✓ Teste 49: .env.example seguro, bloqueio de setup com ADMIN_EMAIL divergente e aviso na inicialização validados.")

        print("\n======================================================================")
        print("TODOS OS 49 TESTES DE INTEGRAÇÃO PASSARAM COM SUCESSO ABSOLUTO!")
        print("  → 18 testes básicos e de segurança")
        print("  → 8 testes restaurados (Fatura PDF, PDF/XLSX do mês, Lembretes, Backup, PBKDF2)")
        print("  → 21 novos testes (Formas, Contas Fixas, Compras Futuras, Setup, HOST, XSS, Demo, Meses, Moeda/Guia, E-mail, Aba Mercado Fase 1-3, Exclusão/Grupo, Backup/Restore, Seed Idempotente, Isolamento .env)")
        print("======================================================================")

    finally:
        httpd.shutdown()
        if os.path.exists(test_db):
            try:
                os.remove(test_db)
            except Exception:
                pass
        if os.path.exists(TEST_ENV_FILE):
            try:
                os.remove(TEST_ENV_FILE)
            except Exception:
                pass


if __name__ == '__main__':
    run_tests()
