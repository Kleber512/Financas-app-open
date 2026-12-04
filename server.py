#!/usr/bin/env python3
"""
Finanças Pessoais Abertas - Webapp Completo de Controle Financeiro Pessoal
Backend HTTP Server com SQLite, API REST, Autenticação, Lembretes por E-mail e Suporte PWA.
Execução 100% autônoma com Python 3 (sem dependências externas obrigatórias).
"""

import os
import sys
import re
import json
import html
import unicodedata
import tempfile
from decimal import Decimal, ROUND_HALF_UP
import sqlite3
import hashlib
import hmac
import secrets
import mimetypes
import smtplib
import ssl
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime, timedelta, date
from http.server import HTTPServer, BaseHTTPRequestHandler
import socketserver
import urllib.parse
import urllib.request
import threading
import time

try:
    import reports
except ImportError:
    reports = None

def is_demo_mode():
    """Retorna True quando o servidor está em modo demonstração (--demo ou DEMO_MODE=1)."""
    return '--demo' in sys.argv or os.environ.get('DEMO_MODE') == '1'

DEMO_IGNORED_ENV_VARS = (
    'ADMIN_EMAIL',
    'APP_SECRET',
    'EMAIL_PROVIDER',
    'RESEND_API_KEY',
    'SMTP_HOST',
    'SMTP_PORT',
    'SMTP_USER',
    'SMTP_PASS',
    'SMTP_SSL',
)

def get_env_file_path():
    """Retorna o caminho do arquivo .env (respeitando ENV_FILE se definido)."""
    return os.environ.get('ENV_FILE') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '.env')

def load_env_file():
    """Carrega variáveis do arquivo .env para o os.environ sem sobrescrever variáveis já exportadas."""
    if is_demo_mode():
        return
    env_file = get_env_file_path()
    if not os.path.exists(env_file):
        return
    try:
        with open(env_file, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith('#'):
                    continue
                if '=' in line:
                    key, val = line.split('=', 1)
                    key = key.strip()
                    val = val.strip().strip("'\"")
                    if key not in os.environ:
                        os.environ[key] = val
    except Exception as e:
        print(f"[Aviso] Falha ao ler .env: {e}")

load_env_file()

DB_PATH = os.environ.get('DB_PATH') or os.path.join(os.path.dirname(os.path.abspath(__file__)), 'financas.db')
STATIC_DIR = os.environ.get('STATIC_DIR') or os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static')
BACKUP_DIR = os.environ.get('BACKUP_DIR') or os.path.join(os.path.dirname(os.path.abspath(__file__)), 'backups')
PORT = int(os.environ.get('PORT', 8000))
HOST = os.environ.get('HOST', '127.0.0.1')
APP_SECRET = '' if is_demo_mode() else os.environ.get('APP_SECRET', '')
SETUP_CODE = None

# Ensure backup and static dirs exist
os.makedirs(BACKUP_DIR, exist_ok=True)
try:
    os.makedirs(STATIC_DIR, exist_ok=True)
    os.makedirs(os.path.join(STATIC_DIR, 'css'), exist_ok=True)
    os.makedirs(os.path.join(STATIC_DIR, 'js'), exist_ok=True)
    os.makedirs(os.path.join(STATIC_DIR, 'icons'), exist_ok=True)
except OSError:
    pass

# Database Helpers
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn

def get_app_config():
    """Retorna dicionário de configurações unificando Banco de Dados e Variáveis de Ambiente (.env)."""
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT key, value FROM config")
    cfgs = {r['key']: r['value'] for r in c.fetchall()}
    conn.close()

    # Variáveis de ambiente (.env) têm precedência para segurança e credenciais (exceto em modo demo)
    if not is_demo_mode():
        env_mappings = {
            'admin_email': 'ADMIN_EMAIL',
            'email_provider': 'EMAIL_PROVIDER',
            'smtp_host': 'SMTP_HOST',
            'smtp_port': 'SMTP_PORT',
            'smtp_user': 'SMTP_USER',
            'smtp_pass': 'SMTP_PASS',
            'smtp_ssl': 'SMTP_SSL',
            'resend_api_key': 'RESEND_API_KEY'
        }
        for cfg_key, env_var in env_mappings.items():
            val = os.environ.get(env_var)
            if val is not None and val != '':
                cfgs[cfg_key] = val
    return cfgs

def set_env_var(key, val):
    """Atualiza variável no ambiente e persiste no arquivo .env local com permissões restritas."""
    if is_demo_mode():
        return
    os.environ[key] = str(val)
    env_file = get_env_file_path()
    lines = []
    if os.path.exists(env_file):
        try:
            with open(env_file, 'r', encoding='utf-8') as f:
                lines = f.readlines()
        except Exception:
            lines = []

    found = False
    new_lines = []
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith('#') and '=' in stripped:
            k = stripped.split('=', 1)[0].strip()
            if k == key:
                new_lines.append(f"{key}={val}\n")
                found = True
                continue
        new_lines.append(line)

    if not found:
        if new_lines and not new_lines[-1].endswith('\n'):
            new_lines.append('\n')
        new_lines.append(f"{key}={val}\n")

    try:
        with open(env_file, 'w', encoding='utf-8') as f:
            f.writelines(new_lines)
        os.chmod(env_file, 0o600)
    except Exception as e:
        print(f"[Aviso] Falha ao persistir .env: {e}")

def perform_daily_backup():
    """Cria cópia diária consistente do banco de dados SQLite e mantém rotação dos últimos 14 backups."""
    try:
        os.makedirs(BACKUP_DIR, exist_ok=True)
        today_tag = date.today().strftime('%Y%m%d')
        dest_file = os.path.join(BACKUP_DIR, f"financas_auto_{today_tag}.db")

        if not os.path.exists(dest_file):
            src_conn = sqlite3.connect(DB_PATH)
            dst_conn = sqlite3.connect(dest_file)
            with dst_conn:
                src_conn.backup(dst_conn)
            dst_conn.close()
            src_conn.close()
            print(f"[Backup Diário] Cópia de segurança criada com sucesso: {dest_file}")

        # Rotação de backups: manter os últimos 14
        auto_files = [
            os.path.join(BACKUP_DIR, f)
            for f in os.listdir(BACKUP_DIR)
            if f.startswith('financas_auto_') and f.endswith('.db')
        ]
        auto_files.sort()
        while len(auto_files) > 14:
            oldest = auto_files.pop(0)
            try:
                os.remove(oldest)
                print(f"[Backup Diário] Backup antigo removido (rotação dos últimos 14 dias): {oldest}")
            except Exception as e:
                print(f"[Backup Diário] Falha ao remover backup antigo {oldest}: {e}")
    except Exception as e:
        print(f"[Backup Diário] Erro ao executar rotina de backup: {e}")

PBKDF2_ITERATIONS = 600000

def hash_password(password, salt=None):
    """Gera hash PBKDF2-SHA256 com 600.000 iterações. O hash armazenado tem formato 'iterations:hexhash'."""
    if not salt:
        salt = secrets.token_hex(16)
    hashed = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt.encode('utf-8'), PBKDF2_ITERATIONS)
    return f"{PBKDF2_ITERATIONS}:{hashed.hex()}", salt

def verify_password(password, salt, stored_hash):
    """Verifica senha contra hash armazenado. Suporta hashes legados (100k iterações, sem prefixo)
    e hashes modernos (formato 'iterations:hexhash').
    Retorna (is_valid, needs_rehash) onde needs_rehash=True indica que deve ser re-hasheado."""
    if ':' in stored_hash:
        # Formato moderno: 'iterations:hexhash'
        try:
            iters_str, hex_hash = stored_hash.split(':', 1)
            iters = int(iters_str)
        except (ValueError, TypeError):
            return False, False
        test_hash = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt.encode('utf-8'), iters).hex()
        is_valid = hmac.compare_digest(test_hash, hex_hash)
        needs_rehash = is_valid and (iters != PBKDF2_ITERATIONS)
        return is_valid, needs_rehash
    else:
        # Formato legado: apenas hexhash sem prefixo (100k iterações)
        test_hash = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt.encode('utf-8'), 100000).hex()
        is_valid = hmac.compare_digest(test_hash, stored_hash)
        return is_valid, is_valid  # legado válido sempre precisa de re-hash

def init_db():
    conn = get_db()
    c = conn.cursor()
    
    # Config
    c.execute('''
    CREATE TABLE IF NOT EXISTS config (
        key TEXT PRIMARY KEY,
        value TEXT
    )''')
    
    # Sessions
    c.execute('''
    CREATE TABLE IF NOT EXISTS sessions (
        token TEXT PRIMARY KEY,
        created_at TEXT,
        expires_at TEXT
    )''')
    
    # Rate Limiting & Account Lockout
    c.execute('''
    CREATE TABLE IF NOT EXISTS login_attempts (
        identifier TEXT PRIMARY KEY,
        failed_count INTEGER DEFAULT 0,
        locked_until TEXT,
        last_attempt TEXT
    )''')
    
    # Months configuration
    c.execute('''
    CREATE TABLE IF NOT EXISTS meses (
        mes_ref TEXT PRIMARY KEY,
        renda_fixa REAL DEFAULT 0.0,
        limite_gastos REAL DEFAULT 0.0,
        criado_em TEXT
    )''')
    
    # Categories
    c.execute('''
    CREATE TABLE IF NOT EXISTS categorias (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT UNIQUE NOT NULL,
        cor TEXT DEFAULT '#4f46e5',
        icone TEXT DEFAULT 'tag',
        descricao_livre INTEGER DEFAULT 0,
        ordem INTEGER DEFAULT 0,
        ativo INTEGER DEFAULT 1
    )''')
    
    # Category limits
    c.execute('''
    CREATE TABLE IF NOT EXISTS limites_categoria (
        categoria_id INTEGER,
        mes_ref TEXT,
        limite REAL,
        PRIMARY KEY (categoria_id, mes_ref),
        FOREIGN KEY (categoria_id) REFERENCES categorias(id) ON DELETE CASCADE
    )''')
    
    # Formas de Pagamento (Cartões / Outros)
    c.execute('''
    CREATE TABLE IF NOT EXISTS cartoes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT UNIQUE NOT NULL,
        tipo TEXT DEFAULT 'credito',
        cor TEXT DEFAULT '#10b981',
        dia_fechamento INTEGER DEFAULT 1,
        dia_vencimento INTEGER DEFAULT 10,
        limite REAL DEFAULT 0.0,
        ativo INTEGER DEFAULT 1
    )''')
    # Migrações seguras: adicionar campos se a tabela já existir
    try:
        c.execute("ALTER TABLE cartoes ADD COLUMN dia_fechamento INTEGER DEFAULT 1")
    except Exception:
        pass
    try:
        c.execute("ALTER TABLE cartoes ADD COLUMN dia_vencimento INTEGER DEFAULT 10")
    except Exception:
        pass
    try:
        c.execute("ALTER TABLE cartoes ADD COLUMN limite REAL DEFAULT 0.0")
    except Exception:
        pass
    
    # Expenses / Transactions
    c.execute('''
    CREATE TABLE IF NOT EXISTS lancamentos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        mes_ref TEXT NOT NULL,
        data_compra TEXT,
        categoria_id INTEGER NOT NULL,
        cartao_id INTEGER NOT NULL,
        valor REAL NOT NULL,
        descricao TEXT,
        parcelado INTEGER DEFAULT 0,
        parcela_atual INTEGER DEFAULT 1,
        total_parcelas INTEGER DEFAULT 1,
        grupo_parcela_id TEXT,
        revisar INTEGER DEFAULT 0,
        revisar_motivo TEXT,
        criado_em TEXT,
        compra_mercado_id INTEGER,
        FOREIGN KEY (categoria_id) REFERENCES categorias(id),
        FOREIGN KEY (cartao_id) REFERENCES cartoes(id)
    )''')
    c.execute("PRAGMA table_info(lancamentos)")
    lanc_cols = {r['name'] for r in c.fetchall()}
    if 'compra_mercado_id' not in lanc_cols:
        c.execute("ALTER TABLE lancamentos ADD COLUMN compra_mercado_id INTEGER")
    
    # Fixed bills
    c.execute('''
    CREATE TABLE IF NOT EXISTS contas_fixas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        valor REAL NOT NULL,
        dia_vencimento INTEGER NOT NULL,
        dias_aviso TEXT DEFAULT '3,0',
        ativo INTEGER DEFAULT 1
    )''')
    try:
        c.execute("ALTER TABLE contas_fixas ADD COLUMN dias_aviso TEXT DEFAULT '3,0'")
    except Exception:
        pass
    
    # Fixed bills status per month
    c.execute('''
    CREATE TABLE IF NOT EXISTS contas_fixas_status (
        conta_fixa_id INTEGER,
        mes_ref TEXT,
        pago INTEGER DEFAULT 0,
        data_pagamento TEXT,
        valor_pago REAL,
        PRIMARY KEY (conta_fixa_id, mes_ref),
        FOREIGN KEY (conta_fixa_id) REFERENCES contas_fixas(id) ON DELETE CASCADE
    )''')
    
    # Extra income
    c.execute('''
    CREATE TABLE IF NOT EXISTS rendas_extras (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        mes_ref TEXT NOT NULL,
        data TEXT NOT NULL,
        origem TEXT NOT NULL,
        valor REAL NOT NULL,
        descricao TEXT
    )''')
    
    # Debts
    c.execute('''
    CREATE TABLE IF NOT EXISTS dividas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        credor TEXT NOT NULL,
        valor_total REAL NOT NULL,
        valor_pago REAL DEFAULT 0.00,
        descricao TEXT,
        status TEXT DEFAULT 'ativa',
        criado_em TEXT
    )''')
    
    # Debt payment history
    c.execute('''
    CREATE TABLE IF NOT EXISTS dividas_pagamentos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        divida_id INTEGER NOT NULL,
        mes_ref TEXT NOT NULL,
        data TEXT NOT NULL,
        valor REAL NOT NULL,
        observacao TEXT,
        FOREIGN KEY (divida_id) REFERENCES dividas(id) ON DELETE CASCADE
    )''')
    
    # Financial Reserve
    c.execute('''
    CREATE TABLE IF NOT EXISTS reserva_movimentacoes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        mes_ref TEXT NOT NULL,
        data TEXT NOT NULL,
        tipo TEXT NOT NULL,
        valor REAL NOT NULL,
        descricao TEXT
    )''')

    # Compras Futuras (Planejamento)
    c.execute('''
    CREATE TABLE IF NOT EXISTS compras_futuras (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        valor_estimado REAL NOT NULL DEFAULT 0.0,
        link TEXT DEFAULT '',
        mes_previsto TEXT DEFAULT '',
        prioridade TEXT DEFAULT '',
        observacao TEXT DEFAULT '',
        comprado INTEGER NOT NULL DEFAULT 0,
        valor_final REAL,
        data_compra TEXT,
        lancamento_id INTEGER,
        criado_em TEXT,
        comprado_em TEXT
    )''')

    # Aba Mercado: Mercados, Categorias de Item, Produtos, Compras, Itens e Pagamentos
    c.execute('''
    CREATE TABLE IF NOT EXISTS mercados (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL UNIQUE,
        ativo INTEGER NOT NULL DEFAULT 1,
        ordem INTEGER NOT NULL DEFAULT 0,
        criado_em TEXT
    )''')

    c.execute('''
    CREATE TABLE IF NOT EXISTS categorias_item (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL UNIQUE,
        ordem INTEGER NOT NULL DEFAULT 0
    )''')

    c.execute('''
    CREATE TABLE IF NOT EXISTS produtos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        nome_normalizado TEXT NOT NULL,
        medida REAL NOT NULL,
        unidade TEXT NOT NULL,
        categoria_item_id INTEGER,
        criado_em TEXT,
        FOREIGN KEY (categoria_item_id) REFERENCES categorias_item(id) ON DELETE SET NULL,
        UNIQUE(nome_normalizado, medida, unidade)
    )''')

    c.execute('''
    CREATE TABLE IF NOT EXISTS compras_mercado (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        mercado_id INTEGER NOT NULL,
        data_compra TEXT NOT NULL,
        mes_ref TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'rascunho',
        total_centavos INTEGER NOT NULL DEFAULT 0,
        total REAL NOT NULL DEFAULT 0.0,
        observacao TEXT DEFAULT '',
        criado_em TEXT,
        atualizado_em TEXT,
        FOREIGN KEY (mercado_id) REFERENCES mercados(id)
    )''')

    c.execute('''
    CREATE TABLE IF NOT EXISTS compra_itens (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        compra_id INTEGER NOT NULL,
        produto_id INTEGER NOT NULL,
        quantidade REAL NOT NULL,
        preco_centavos INTEGER NOT NULL,
        preco_unitario REAL NOT NULL,
        total_centavos INTEGER NOT NULL,
        total_item REAL NOT NULL,
        ordem INTEGER NOT NULL DEFAULT 0,
        FOREIGN KEY (compra_id) REFERENCES compras_mercado(id) ON DELETE CASCADE,
        FOREIGN KEY (produto_id) REFERENCES produtos(id)
    )''')

    c.execute('''
    CREATE TABLE IF NOT EXISTS compra_pagamentos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        compra_id INTEGER NOT NULL,
        cartao_id INTEGER NOT NULL,
        valor_centavos INTEGER NOT NULL,
        valor REAL NOT NULL,
        parcelado INTEGER NOT NULL DEFAULT 0,
        total_parcelas INTEGER NOT NULL DEFAULT 1,
        FOREIGN KEY (compra_id) REFERENCES compras_mercado(id) ON DELETE CASCADE,
        FOREIGN KEY (cartao_id) REFERENCES cartoes(id)
    )''')
    
    # Seed non-sensitive defaults only (never auto-create password hash)
    c.execute("SELECT value FROM config WHERE key = 'meta_reserva'")
    if not c.fetchone():
        c.execute("INSERT OR REPLACE INTO config (key, value) VALUES ('meta_reserva', '1000.00')")
        c.execute("INSERT OR REPLACE INTO config (key, value) VALUES ('dias_aviso_vencimento', '3,0')")
    c.execute("SELECT value FROM config WHERE key = 'alerta_meta_debito'")
    if not c.fetchone():
        c.execute("INSERT OR REPLACE INTO config (key, value) VALUES ('alerta_meta_debito', '1')")
    
    conn.commit()
    conn.close()


def sanitize_http_url(url: str) -> tuple[bool, str]:
    """Valida que a URL seja vazia ou use estritamente http:// ou https://."""
    raw = str(url or '').strip()
    if not raw:
        return True, ''
    parsed = urllib.parse.urlparse(raw)
    if parsed.scheme.lower() in ('http', 'https') and parsed.netloc:
        return True, raw
    return False, ''


def create_lancamento_record(c, body: dict) -> tuple[int, dict]:
    """Cria um lançamento (à vista ou parcelado em forma de pagamento crédito).

    Retorna (http_status, payload_dict). Não faz commit/close na conexão.
    """
    mes_ref = body.get('mes_ref')
    data_compra = body.get('data_compra') or None
    categoria_id = body.get('categoria_id')
    cartao_id = body.get('cartao_id')
    descricao = str(body.get('descricao', '') or '').strip()
    revisar = 1 if body.get('revisar') else 0
    revisar_motivo = str(body.get('revisar_motivo', '') or '').strip()

    parcelado = 1 if body.get('parcelado') else 0
    total_parcelas = int(body.get('total_parcelas', 1) or 1)
    tipo_valor = body.get('tipo_valor', 'parcela')  # 'total' ou 'parcela'
    valor_informado = float(body.get('valor', 0.0) or 0.0)
    compra_mercado_id = body.get('compra_mercado_id')
    if compra_mercado_id is not None:
        compra_mercado_id = int(compra_mercado_id)

    if not mes_ref or not categoria_id or not cartao_id or valor_informado <= 0:
        return 400, {'error': 'Preencha todos os campos obrigatórios.'}

    c.execute("SELECT nome, tipo FROM cartoes WHERE id = ?", (cartao_id,))
    cartao_row = c.fetchone()
    if not cartao_row:
        return 400, {'error': 'Forma de pagamento não encontrada.'}

    is_credito = (cartao_row['tipo'] == 'credito')

    c.execute("SELECT value FROM config WHERE key = 'alerta_meta_debito'")
    cfg_alerta_row = c.fetchone()
    alerta_habilitado = (cfg_alerta_row['value'] != '0') if cfg_alerta_row else True
    alerta_debito = bool(is_credito and alerta_habilitado)

    if not is_credito:
        parcelado = 0
    elif parcelado:
        total_parcelas = max(2, min(24, total_parcelas))

    now_str = datetime.now().isoformat()

    if parcelado and total_parcelas > 1:
        if tipo_valor == 'total':
            valor_parcela = round(valor_informado / total_parcelas, 2)
        else:
            valor_parcela = round(valor_informado, 2)

        grupo_id = f"parc_{secrets.token_hex(8)}"
        ano, mes = map(int, mes_ref.split('-'))

        data_base = None
        if data_compra:
            try:
                data_base = datetime.strptime(data_compra, '%Y-%m-%d').date()
            except Exception:
                data_base = None

        first_id = None
        for i in range(1, total_parcelas + 1):
            cur_mes = mes + (i - 1)
            cur_ano = ano + (cur_mes - 1) // 12
            cur_mes_num = ((cur_mes - 1) % 12) + 1
            target_mes_ref = f"{cur_ano:04d}-{cur_mes_num:02d}"

            c.execute("INSERT OR IGNORE INTO meses (mes_ref, renda_fixa, limite_gastos, criado_em) VALUES (?, 0.0, 0.0, ?)",
                      (target_mes_ref, now_str))

            cur_data_compra = None
            if data_base:
                try:
                    target_day = min(data_base.day, 28)
                    cur_data_compra = f"{cur_ano:04d}-{cur_mes_num:02d}-{target_day:02d}"
                except Exception:
                    cur_data_compra = data_compra
            elif i == 1:
                cur_data_compra = data_compra

            desc_parc = f"{descricao} ({i}ª de {total_parcelas})" if descricao else f"Parcela {i} de {total_parcelas}"

            c.execute("""
            INSERT INTO lancamentos (mes_ref, data_compra, categoria_id, cartao_id, valor, descricao,
                                    parcelado, parcela_atual, total_parcelas, grupo_parcela_id, revisar, revisar_motivo, criado_em, compra_mercado_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (target_mes_ref, cur_data_compra, categoria_id, cartao_id, valor_parcela, desc_parc,
                  1, i, total_parcelas, grupo_id, revisar if i == 1 else 0, revisar_motivo if i == 1 else '', now_str, compra_mercado_id))
            if first_id is None:
                first_id = c.lastrowid

        return 200, {
            'success': True,
            'id': first_id,
            'message': f'Compra parcelada em {total_parcelas}x de R$ {valor_parcela:.2f} distribuída com sucesso!',
            'alerta_meta_debito': alerta_debito,
            'cartao_nome': cartao_row['nome']
        }

    c.execute("INSERT OR IGNORE INTO meses (mes_ref, renda_fixa, limite_gastos, criado_em) VALUES (?, 0.0, 0.0, ?)",
              (mes_ref, now_str))
    c.execute("""
    INSERT INTO lancamentos (mes_ref, data_compra, categoria_id, cartao_id, valor, descricao,
                            parcelado, parcela_atual, total_parcelas, revisar, revisar_motivo, criado_em, compra_mercado_id)
    VALUES (?, ?, ?, ?, ?, ?, 0, 1, 1, ?, ?, ?, ?)
    """, (mes_ref, data_compra, categoria_id, cartao_id, valor_informado, descricao, revisar, revisar_motivo, now_str, compra_mercado_id))
    new_id = c.lastrowid
    return 200, {
        'success': True,
        'id': new_id,
        'message': 'Lançamento salvo com sucesso!',
        'alerta_meta_debito': alerta_debito,
        'cartao_nome': cartao_row['nome']
    }

def seed_initial_data():
    """Insere dados iniciais padrão apenas UMA vez por conjunto, controlado por marcas na tabela config."""
    conn = get_db()
    c = conn.cursor()

    def _has_seed_flag(key: str) -> bool:
        c.execute("SELECT value FROM config WHERE key = ?", (key,))
        row = c.fetchone()
        return bool(row and row['value'] == '1')

    def _set_seed_flag(key: str):
        c.execute("INSERT OR REPLACE INTO config (key, value) VALUES (?, '1')", (key,))

    # 1. Categorias de gasto padrão
    if not _has_seed_flag('seed_categorias_v1'):
        c.execute("SELECT COUNT(*) FROM categorias")
        if c.fetchone()[0] == 0:
            categorias_padrao = [
                ('Mercado',      '#059669', 'shopping-cart', 0, 1),
                ('Transporte',   '#2563eb', 'car',            0, 2),
                ('Alimentação',  '#ea580c', 'utensils',       0, 3),
                ('Saúde',        '#dc2626', 'plus-circle',    0, 4),
                ('Lazer',        '#7c3aed', 'gamepad',        0, 5),
                ('Contas',       '#0891b2', 'file-text',      0, 6),
                ('Outros',       '#6b7280', 'tag',            1, 7),
            ]
            for nome, cor, icone, desc_livre, ordem in categorias_padrao:
                c.execute(
                    "INSERT OR IGNORE INTO categorias (nome, cor, icone, descricao_livre, ordem, ativo) VALUES (?, ?, ?, ?, ?, 1)",
                    (nome, cor, icone, desc_livre, ordem)
                )
        _set_seed_flag('seed_categorias_v1')

    # 2. Mercados padrão
    if not _has_seed_flag('seed_mercados_v1'):
        c.execute("SELECT COUNT(*) FROM mercados")
        if c.fetchone()[0] == 0:
            now_str = datetime.now().isoformat()
            mercados_padrao = [
                'Guanabara',
                'Dom Atacadista',
                'Assaí',
                'Pão de Açúcar',
                "Sam's Club",
                'Prezunic',
                'Rede Economia',
                'Princesa',
                'Atacadão',
            ]
            for idx, nome in enumerate(mercados_padrao, start=1):
                c.execute(
                    "INSERT OR IGNORE INTO mercados (nome, ativo, ordem, criado_em) VALUES (?, 1, ?, ?)",
                    (nome, idx, now_str)
                )
        _set_seed_flag('seed_mercados_v1')

    # 3. Categorias de item padrão
    if not _has_seed_flag('seed_categorias_item_v1'):
        c.execute("SELECT COUNT(*) FROM categorias_item")
        if c.fetchone()[0] == 0:
            cats_item_padrao = [
                'Hortifruti',
                'Carnes e peixes',
                'Laticínios e frios',
                'Padaria',
                'Mercearia',
                'Bebidas',
                'Limpeza',
                'Higiene e beleza',
                'Congelados',
                'Pet',
                'Outros',
            ]
            for idx, nome in enumerate(cats_item_padrao, start=1):
                c.execute(
                    "INSERT OR IGNORE INTO categorias_item (nome, ordem) VALUES (?, ?)",
                    (nome, idx)
                )
        _set_seed_flag('seed_categorias_item_v1')

    conn.commit()
    conn.close()


MERCADO_UNIDADES = ('un', 'g', 'kg', 'ml', 'L', 'pct', 'cx', 'dz')
MERCADO_MAX_TEXT = 120


def normalizar_nome_produto(nome: str) -> str:
    """Normaliza nome do produto (minúsculas, sem acentos, espaços únicos, '5kg' -> '5 kg')."""
    raw = str(nome or '').strip()
    nfd = unicodedata.normalize('NFD', raw)
    sem_acentos = ''.join(ch for ch in nfd if unicodedata.category(ch) != 'Mn')
    lower = sem_acentos.lower()
    lower = re.sub(r'(\d+(?:[.,]\d+)?)\s*(un|g|kg|ml|l|pct|cx|dz)\b', r'\1 \2', lower)
    return re.sub(r'\s+', ' ', lower).strip()


def to_centavos(valor) -> int:
    """Converte valor monetário para centavos inteiros sem erro de ponto flutuante."""
    d = Decimal(str(valor if valor not in (None, '') else 0))
    return int((d * Decimal('100')).quantize(Decimal('1'), rounding=ROUND_HALF_UP))


def calcular_total_item_centavos(quantidade, preco_centavos: int) -> int:
    """Calcula quantidade (até 3 casas) * preco_centavos arredondado para centavos inteiros."""
    q = Decimal(str(quantidade)).quantize(Decimal('0.001'), rounding=ROUND_HALF_UP)
    p = Decimal(int(preco_centavos))
    return int((q * p).quantize(Decimal('1'), rounding=ROUND_HALF_UP))


def normalizar_preco_base(preco_centavos: int, medida: float, unidade: str):
    """Normaliza preço para unidade-base: R$/kg, R$/L ou R$/un."""
    try:
        m = float(medida)
    except (TypeError, ValueError):
        return None, None
    if m <= 0 or preco_centavos < 0:
        return None, None
    preco_reais = Decimal(int(preco_centavos)) / Decimal('100')
    m_dec = Decimal(str(m))
    if unidade == 'g':
        fator = m_dec / Decimal('1000')
        u_base = 'kg'
    elif unidade == 'kg':
        fator = m_dec
        u_base = 'kg'
    elif unidade == 'ml':
        fator = m_dec / Decimal('1000')
        u_base = 'L'
    elif unidade == 'L':
        fator = m_dec
        u_base = 'L'
    elif unidade in ('un', 'pct', 'cx', 'dz'):
        fator = m_dec
        u_base = 'un'
    else:
        return None, None
    if fator <= 0:
        return None, None
    val = (preco_reais / fator).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    return float(val), u_base


def validar_produto_campos(nome, medida, unidade):
    """Valida campos de produto. Retorna (ok, erro_msg, nome_limpo, nome_norm, medida_num, unidade_limpa)."""
    nome_limpo = str(nome or '').strip()
    if not nome_limpo or len(nome_limpo) > MERCADO_MAX_TEXT:
        return False, f'Nome do produto obrigatório (máx. {MERCADO_MAX_TEXT} caracteres).', '', '', 0.0, ''
    nome_norm = normalizar_nome_produto(nome_limpo)
    if not nome_norm:
        return False, 'Nome do produto inválido.', '', '', 0.0, ''
    try:
        medida_num = float(medida if medida not in (None, '') else 1)
    except (TypeError, ValueError):
        return False, 'Medida inválida.', '', '', 0.0, ''
    if medida_num <= 0:
        return False, 'A medida deve ser maior que zero.', '', '', 0.0, ''
    unidade_limpa = str(unidade or 'un').strip()
    if unidade_limpa not in MERCADO_UNIDADES:
        return False, f'Unidade inválida. Use: {", ".join(MERCADO_UNIDADES)}.', '', '', 0.0, ''
    return True, '', nome_limpo, nome_norm, medida_num, unidade_limpa


def get_or_create_produto(c, nome, medida, unidade, categoria_item_id=None):
    """Obtém produto existente por (nome_normalizado, medida, unidade) ou cria um novo."""
    ok, err, nome_limpo, nome_norm, medida_num, unidade_limpa = validar_produto_campos(nome, medida, unidade)
    if not ok:
        raise ValueError(err)

    cat_id = int(categoria_item_id) if categoria_item_id not in (None, '', 0) else None
    if cat_id is not None:
        c.execute("SELECT id FROM categorias_item WHERE id = ?", (cat_id,))
        if not c.fetchone():
            raise ValueError('Categoria de item não encontrada.')

    c.execute(
        "SELECT id, nome, nome_normalizado, medida, unidade, categoria_item_id FROM produtos WHERE nome_normalizado = ? AND medida = ? AND unidade = ?",
        (nome_norm, medida_num, unidade_limpa),
    )
    row = c.fetchone()
    if row:
        if cat_id is not None and row['categoria_item_id'] is None:
            c.execute("UPDATE produtos SET categoria_item_id = ? WHERE id = ?", (cat_id, row['id']))
        return dict(row)

    now_str = datetime.now().isoformat()
    c.execute(
        "INSERT INTO produtos (nome, nome_normalizado, medida, unidade, categoria_item_id, criado_em) VALUES (?, ?, ?, ?, ?, ?)",
        (nome_limpo, nome_norm, medida_num, unidade_limpa, cat_id, now_str),
    )
    return {
        'id': c.lastrowid,
        'nome': nome_limpo,
        'nome_normalizado': nome_norm,
        'medida': medida_num,
        'unidade': unidade_limpa,
        'categoria_item_id': cat_id,
    }


def recalcular_total_compra(c, compra_id: int) -> tuple[int, float]:
    """Recalcula e atualiza total_centavos e total da compra."""
    c.execute("SELECT COALESCE(SUM(total_centavos), 0) AS s FROM compra_itens WHERE compra_id = ?", (compra_id,))
    total_centavos = int(c.fetchone()['s'])
    total_reais = round(total_centavos / 100.0, 2)
    c.execute(
        "UPDATE compras_mercado SET total_centavos = ?, total = ?, atualizado_em = ? WHERE id = ?",
        (total_centavos, total_reais, datetime.now().isoformat(), compra_id),
    )
    return total_centavos, total_reais


def get_or_create_categoria_mercado(c) -> int:
    """Retorna o ID da categoria de gasto 'Mercado' (criando se não existir)."""
    c.execute("SELECT id FROM categorias WHERE LOWER(nome) = 'mercado' ORDER BY id ASC LIMIT 1")
    row = c.fetchone()
    if row:
        c.execute("UPDATE categorias SET ativo = 1 WHERE id = ?", (row['id'],))
        return int(row['id'])
    c.execute("SELECT COALESCE(MAX(ordem), 0) + 1 AS prox FROM categorias")
    ordem = int(c.fetchone()['prox'])
    c.execute(
        "INSERT INTO categorias (nome, cor, icone, descricao_livre, ordem, ativo) VALUES ('Mercado', '#059669', 'shopping-cart', 0, ?, 1)",
        (ordem,),
    )
    return int(c.lastrowid)


def aplicar_pagamentos_e_lancamentos(c, compra_row, mercado_nome: str, pagamentos_input: list):
    """Valida soma exata dos pagamentos e cria/regenera compra_pagamentos e lancamentos vinculados."""
    if not isinstance(pagamentos_input, list) or len(pagamentos_input) == 0:
        return 400, {'error': 'Informe pelo menos uma forma de pagamento.'}

    total_centavos = int(compra_row['total_centavos'])
    if total_centavos <= 0:
        return 400, {'error': 'A compra precisa ter total maior que zero para ser finalizada.'}

    pagamentos_norm = []
    soma_centavos = 0
    for idx, p in enumerate(pagamentos_input, start=1):
        if not isinstance(p, dict):
            return 400, {'error': f'Pagamento #{idx} inválido.'}
        try:
            cartao_id = int(p.get('cartao_id'))
        except (TypeError, ValueError):
            return 400, {'error': f'Forma de pagamento inválida na parte #{idx}.'}

        c.execute("SELECT id, nome, tipo FROM cartoes WHERE id = ?", (cartao_id,))
        cartao_row = c.fetchone()
        if not cartao_row:
            return 400, {'error': f'Forma de pagamento #{cartao_id} não encontrada.'}

        try:
            v_centavos = to_centavos(p.get('valor', 0))
        except Exception:
            return 400, {'error': f'Valor inválido na parte #{idx}.'}
        if v_centavos <= 0:
            return 400, {'error': f'O valor da parte #{idx} deve ser maior que zero.'}

        parcelado = 1 if p.get('parcelado') else 0
        try:
            total_parcelas = int(p.get('total_parcelas', 1) or 1)
        except (TypeError, ValueError):
            return 400, {'error': f'Número de parcelas inválido na parte #{idx}.'}

        if cartao_row['tipo'] != 'credito':
            parcelado = 0
            total_parcelas = 1
        elif parcelado:
            if total_parcelas < 2 or total_parcelas > 24:
                return 400, {'error': 'Parcelas devem estar entre 2 e 24.'}
        else:
            total_parcelas = 1

        soma_centavos += v_centavos
        pagamentos_norm.append({
            'cartao_id': cartao_id,
            'valor_centavos': v_centavos,
            'valor': round(v_centavos / 100.0, 2),
            'parcelado': parcelado,
            'total_parcelas': total_parcelas,
        })

    if soma_centavos != total_centavos:
        diff_centavos = total_centavos - soma_centavos
        diff_reais = round(diff_centavos / 100.0, 2)
        return 400, {
            'error': f'A soma dos pagamentos (R$ {soma_centavos / 100.0:.2f}) deve ser exatamente igual ao total da compra (R$ {total_centavos / 100.0:.2f}). Diferença: R$ {diff_reais:.2f}.',
            'diferenca': diff_reais,
            'soma_pagamentos': round(soma_centavos / 100.0, 2),
            'total_compra': round(total_centavos / 100.0, 2),
        }

    compra_id = int(compra_row['id'])
    cat_mercado_id = get_or_create_categoria_mercado(c)
    descricao = f"Mercado: {mercado_nome}"

    c.execute("DELETE FROM lancamentos WHERE compra_mercado_id = ?", (compra_id,))
    c.execute("DELETE FROM compra_pagamentos WHERE compra_id = ?", (compra_id,))

    lancamentos_criados = []
    for p in pagamentos_norm:
        c.execute("""
        INSERT INTO compra_pagamentos (compra_id, cartao_id, valor_centavos, valor, parcelado, total_parcelas)
        VALUES (?, ?, ?, ?, ?, ?)
        """, (compra_id, p['cartao_id'], p['valor_centavos'], p['valor'], p['parcelado'], p['total_parcelas']))

        st, res = create_lancamento_record(c, {
            'mes_ref': compra_row['mes_ref'],
            'data_compra': compra_row['data_compra'],
            'categoria_id': cat_mercado_id,
            'cartao_id': p['cartao_id'],
            'valor': p['valor'],
            'descricao': descricao,
            'parcelado': p['parcelado'],
            'total_parcelas': p['total_parcelas'],
            'tipo_valor': 'total',
            'compra_mercado_id': compra_id,
        })
        if st != 200:
            return st, res
        lancamentos_criados.append(res.get('id'))

    return 200, {'lancamentos_ids': lancamentos_criados}


def _ultimo_preco_outros_mercados(c, produto_ids: list, mercado_atual_id: int) -> dict:
    """Para cada produto_id, busca último preço em cada OUTRO mercado (compras finalizadas)."""
    if not produto_ids:
        return {}
    placeholders = ','.join(['?'] * len(produto_ids))
    c.execute(f"""
    SELECT ci.produto_id, cm.mercado_id, m.nome AS mercado_nome, cm.data_compra, cm.id AS compra_id,
           ci.preco_centavos, ci.preco_unitario, p.medida, p.unidade
    FROM compra_itens ci
    JOIN compras_mercado cm ON ci.compra_id = cm.id
    JOIN mercados m ON cm.mercado_id = m.id
    JOIN produtos p ON ci.produto_id = p.id
    WHERE cm.status = 'finalizada'
      AND cm.mercado_id != ?
      AND ci.produto_id IN ({placeholders})
    ORDER BY cm.data_compra DESC, cm.id DESC
    """, [mercado_atual_id] + produto_ids)

    por_prod_mercado = {}
    for r in c.fetchall():
        pid = r['produto_id']
        mid = r['mercado_id']
        key = (pid, mid)
        if key not in por_prod_mercado:
            p_base, u_base = normalizar_preco_base(r['preco_centavos'], r['medida'], r['unidade'])
            por_prod_mercado[key] = {
                'produto_id': pid,
                'mercado_id': mid,
                'mercado_nome': r['mercado_nome'],
                'data_compra': r['data_compra'],
                'preco_centavos': r['preco_centavos'],
                'preco_unitario': r['preco_unitario'],
                'preco_base': p_base,
                'unidade_base': u_base,
            }
    return por_prod_mercado


def build_compra_detalhes(c, compra_id: int):
    """Monta visão completa da compra com itens, comparação de preços e pagamentos."""
    c.execute("""
    SELECT cm.*, m.nome AS mercado_nome
    FROM compras_mercado cm
    JOIN mercados m ON cm.mercado_id = m.id
    WHERE cm.id = ?
    """, (compra_id,))
    compra_row = c.fetchone()
    if not compra_row:
        return None
    compra = dict(compra_row)

    c.execute("""
    SELECT ci.*, p.nome AS produto_nome, p.nome_normalizado, p.medida, p.unidade, p.categoria_item_id,
           cat.nome AS categoria_item_nome
    FROM compra_itens ci
    JOIN produtos p ON ci.produto_id = p.id
    LEFT JOIN categorias_item cat ON p.categoria_item_id = cat.id
    WHERE ci.compra_id = ?
    ORDER BY ci.ordem ASC, ci.id ASC
    """, (compra_id,))
    itens_raw = [dict(r) for r in c.fetchall()]

    prod_ids = list({it['produto_id'] for it in itens_raw})
    outros_precos = _ultimo_preco_outros_mercados(c, prod_ids, compra['mercado_id'])

    mercados_outros_map = {}
    for (_, mid), info in outros_precos.items():
        mercados_outros_map.setdefault(mid, {'nome': info['mercado_nome'], 'por_prod': {}})
        mercados_outros_map[mid]['por_prod'][info['produto_id']] = info

    itens = []
    for it in itens_raw:
        p_base, u_base = normalizar_preco_base(it['preco_centavos'], it['medida'], it['unidade'])
        it['preco_base'] = p_base
        it['unidade_base'] = u_base

        # Menor preço normalizado já pago em OUTRO mercado
        melhor = None
        for (pid, _), info in outros_precos.items():
            if pid != it['produto_id'] or info['preco_base'] is None:
                continue
            if melhor is None or info['preco_base'] < melhor['preco_base']:
                melhor = dict(info)
        if melhor and p_base is not None:
            melhor['mais_barato'] = (melhor['preco_base'] < p_base)
        elif melhor:
            melhor['mais_barato'] = False
        it['melhor_outro_mercado'] = melhor
        itens.append(it)

    # Resumo comparativo por outro mercado
    comparacao_mercados = []
    for mid, mdata in mercados_outros_map.items():
        total_outro_centavos = 0
        sem_preco = 0
        com_preco = 0
        for it in itens:
            info = mdata['por_prod'].get(it['produto_id'])
            if info:
                total_outro_centavos += calcular_total_item_centavos(it['quantidade'], info['preco_centavos'])
                com_preco += 1
            else:
                sem_preco += 1
        total_outro = round(total_outro_centavos / 100.0, 2)
        comparacao_mercados.append({
            'mercado_id': mid,
            'mercado_nome': mdata['nome'],
            'total_neste_mercado': compra['total'],
            'total_outro_mercado': total_outro,
            'itens_com_preco': com_preco,
            'itens_sem_preco': sem_preco,
            'texto_resumo': f"neste mercado: R$ {compra['total']:.2f}; os mesmos itens no mercado {mdata['nome']}, pelos últimos preços conhecidos: R$ {total_outro:.2f} ({sem_preco} itens sem preço lá)",
        })
    comparacao_mercados.sort(key=lambda x: (x['itens_sem_preco'], x['total_outro_mercado']))

    c.execute("""
    SELECT cp.*, crt.nome AS cartao_nome, crt.tipo AS cartao_tipo
    FROM compra_pagamentos cp
    JOIN cartoes crt ON cp.cartao_id = crt.id
    WHERE cp.compra_id = ?
    ORDER BY cp.id ASC
    """, (compra_id,))
    pagamentos = [dict(r) for r in c.fetchall()]

    c.execute("""
    SELECT id, mes_ref, data_compra, valor, descricao, parcelado, parcela_atual, total_parcelas, cartao_id
    FROM lancamentos
    WHERE compra_mercado_id = ?
    ORDER BY mes_ref ASC, id ASC
    """, (compra_id,))
    lancamentos_vinculados = [dict(r) for r in c.fetchall()]

    return {
        'compra': compra,
        'itens': itens,
        'pagamentos': pagamentos,
        'lancamentos_vinculados': lancamentos_vinculados,
        'comparacao_mercados': comparacao_mercados,
    }


def comparar_lista_mercados(c, itens_input: list) -> dict:
    """Compara uma lista de compras entre todos os mercados ativos usando último preço conhecido."""
    c.execute("SELECT id, nome FROM mercados WHERE ativo = 1 ORDER BY ordem ASC, id ASC")
    mercados_ativos = [dict(r) for r in c.fetchall()]

    itens_resolvidos = []
    for idx, it in enumerate(itens_input, start=1):
        if not isinstance(it, dict):
            raise ValueError(f'Item #{idx} inválido.')
        try:
            qtd = float(it.get('quantidade', 1))
        except (TypeError, ValueError):
            raise ValueError(f'Quantidade inválida no item #{idx}.')
        if qtd <= 0:
            raise ValueError(f'Quantidade deve ser maior que zero no item #{idx}.')

        prod_id = it.get('produto_id')
        prod = None
        if prod_id:
            c.execute("SELECT id, nome, medida, unidade FROM produtos WHERE id = ?", (int(prod_id),))
            r = c.fetchone()
            if r:
                prod = dict(r)
        if prod is None and it.get('nome'):
            ok, err, _, nome_norm, medida_num, unidade_limpa = validar_produto_campos(
                it.get('nome'), it.get('medida', 1), it.get('unidade', 'un')
            )
            if not ok:
                raise ValueError(err)
            c.execute(
                "SELECT id, nome, medida, unidade FROM produtos WHERE nome_normalizado = ? AND medida = ? AND unidade = ?",
                (nome_norm, medida_num, unidade_limpa),
            )
            r = c.fetchone()
            prod = dict(r) if r else {'id': None, 'nome': str(it.get('nome')).strip(), 'medida': medida_num, 'unidade': unidade_limpa}
        if prod is None:
            raise ValueError(f'Produto não identificado no item #{idx}.')

        itens_resolvidos.append({'produto': prod, 'quantidade': round(qtd, 3)})

    prod_ids = [x['produto']['id'] for x in itens_resolvidos if x['produto']['id'] is not None]
    ultimos = {}
    if prod_ids:
        placeholders = ','.join(['?'] * len(prod_ids))
        c.execute(f"""
        SELECT ci.produto_id, cm.mercado_id, cm.data_compra, cm.id AS compra_id,
               ci.preco_centavos, ci.preco_unitario, p.medida, p.unidade
        FROM compra_itens ci
        JOIN compras_mercado cm ON ci.compra_id = cm.id
        JOIN produtos p ON ci.produto_id = p.id
        WHERE cm.status = 'finalizada' AND ci.produto_id IN ({placeholders})
        ORDER BY cm.data_compra DESC, cm.id DESC
        """, prod_ids)
        for r in c.fetchall():
            key = (r['mercado_id'], r['produto_id'])
            if key not in ultimos:
                p_base, u_base = normalizar_preco_base(r['preco_centavos'], r['medida'], r['unidade'])
                ultimos[key] = {
                    'preco_centavos': r['preco_centavos'],
                    'preco_unitario': r['preco_unitario'],
                    'preco_base': p_base,
                    'unidade_base': u_base,
                    'data_compra': r['data_compra'],
                }

    resultado_mercados = []
    for m in mercados_ativos:
        total_centavos = 0
        com_preco = 0
        sem_preco = 0
        detalhes_itens = []
        for x in itens_resolvidos:
            p = x['produto']
            info = ultimos.get((m['id'], p['id'])) if p['id'] is not None else None
            if info:
                sub_centavos = calcular_total_item_centavos(x['quantidade'], info['preco_centavos'])
                total_centavos += sub_centavos
                com_preco += 1
                detalhes_itens.append({
                    'produto_id': p['id'],
                    'nome': p['nome'],
                    'medida': p['medida'],
                    'unidade': p['unidade'],
                    'quantidade': x['quantidade'],
                    'preco_unitario': info['preco_unitario'],
                    'preco_base': info['preco_base'],
                    'unidade_base': info['unidade_base'],
                    'data_compra': info['data_compra'],
                    'subtotal': round(sub_centavos / 100.0, 2),
                    'sem_preco': False,
                })
            else:
                sem_preco += 1
                detalhes_itens.append({
                    'produto_id': p['id'],
                    'nome': p['nome'],
                    'medida': p['medida'],
                    'unidade': p['unidade'],
                    'quantidade': x['quantidade'],
                    'preco_unitario': None,
                    'preco_base': None,
                    'unidade_base': None,
                    'data_compra': None,
                    'subtotal': 0.0,
                    'sem_preco': True,
                })
        resultado_mercados.append({
            'mercado_id': m['id'],
            'mercado_nome': m['nome'],
            'total_estimado': round(total_centavos / 100.0, 2),
            'itens_com_preco': com_preco,
            'itens_sem_preco': sem_preco,
            'itens': detalhes_itens,
        })

    resultado_mercados.sort(key=lambda r: (r['itens_sem_preco'], r['total_estimado']))
    return {'total_itens': len(itens_resolvidos), 'mercados': resultado_mercados}

# Email Reminder Service
def send_email_notification(to_email, subject, body_html):
    """Envia e-mail via SMTP configurado ou Resend API com dados unificados do .env e DB."""
    cfg = get_app_config()
    
    provider = cfg.get('email_provider', 'smtp')
    resend_key = cfg.get('resend_api_key', '')
    
    # 1. Option Resend API
    if provider == 'resend' or (resend_key and not cfg.get('smtp_host')):
        if not resend_key:
            return False, "Chave da API Resend não configurada."
        url = "https://api.resend.com/emails"
        headers = {
            "Authorization": f"Bearer {resend_key}",
            "Content-Type": "application/json",
            "User-Agent": "MinhasFinancasApp/1.0"
        }
        payload = {
            "from": "Finanças Pessoais Abertas <onboarding@resend.dev>",
            "to": [to_email],
            "subject": subject,
            "html": body_html
        }
        try:
            req = urllib.request.Request(url, data=json.dumps(payload).encode('utf-8'), headers=headers, method='POST')
            with urllib.request.urlopen(req, timeout=10) as resp:
                if resp.status in (200, 201):
                    return True, "E-mail enviado via Resend com sucesso!"
                return False, f"Resposta do Resend: {resp.status}"
        except Exception as e:
            err_txt = str(e)
            if resend_key:
                err_txt = err_txt.replace(resend_key, '***')
            return False, f"Erro ao enviar via Resend: {err_txt}"
            
    # 2. Option SMTP
    smtp_host = cfg.get('smtp_host')
    smtp_port = int(cfg.get('smtp_port', 587))
    smtp_user = cfg.get('smtp_user')
    smtp_pass = cfg.get('smtp_pass')
    smtp_ssl = cfg.get('smtp_ssl', '0') == '1'
    
    if not smtp_host or not smtp_user or not smtp_pass:
        return False, "Configurações de SMTP incompletas. Preencha Servidor, Usuário e Senha de App nas Configurações."
        
    msg = MIMEMultipart('alternative')
    msg['Subject'] = subject
    msg['From'] = f"Finanças Pessoais Abertas <{smtp_user}>"
    msg['To'] = to_email
    msg.attach(MIMEText(body_html, 'html'))
    
    try:
        if smtp_ssl or smtp_port == 465:
            context = ssl.create_default_context()
            with smtplib.SMTP_SSL(smtp_host, smtp_port, context=context, timeout=10) as server:
                server.login(smtp_user, smtp_pass)
                server.sendmail(smtp_user, [to_email], msg.as_string())
        else:
            with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
                server.ehlo()
                context = ssl.create_default_context()
                server.starttls(context=context)
                server.ehlo()
                server.login(smtp_user, smtp_pass)
                server.sendmail(smtp_user, [to_email], msg.as_string())
        return True, "E-mail enviado via SMTP com sucesso!"
    except smtplib.SMTPAuthenticationError:
        return False, (
            "Usuário e senha não aceitos pelo servidor SMTP. "
            "Se estiver usando Gmail ou Outlook, utilize uma Senha de App (16 caracteres sem espaços) "
            "em vez da senha normal da conta."
        )
    except TimeoutError:
        return False, (
            "Tempo esgotado ao conectar ao servidor SMTP. "
            "Se a porta 587 estiver bloqueada na sua rede, tente a porta 465 com 'Usar SSL direto' ativado."
        )
    except Exception as e:
        err_txt = str(e)
        if smtp_pass:
            err_txt = err_txt.replace(smtp_pass, '***')
        low = err_txt.lower()
        if 'timed out' in low or 'timeout' in low:
            return False, (
                "Tempo esgotado ao conectar ao servidor SMTP. "
                "Se a porta 587 estiver bloqueada na sua rede, tente a porta 465 com 'Usar SSL direto' ativado."
            )
        if 'authentication' in low or '535' in low or 'username and password not accepted' in low:
            return False, (
                "Usuário e senha não aceitos pelo servidor SMTP. "
                "Confira o e-mail completo e use uma Senha de App em vez da senha normal."
            )
        return False, f"Erro ao conectar ao SMTP ({err_txt}). Verifique servidor, porta e SSL."

def check_due_bills(today=None):
    """Verifica contas fixas e faturas de crédito que vencem hoje ou nos próximos N dias."""
    if not today:
        today = date.today()
        
    mes_ref = today.strftime('%Y-%m')
    dia_atual = today.day
    
    cfg = get_app_config()
    
    dias_aviso_str = cfg.get('dias_aviso_vencimento', '3,0')
    try:
        dias_aviso_padrao = [int(x.strip()) for x in dias_aviso_str.split(',') if x.strip()]
    except Exception:
        dias_aviso_padrao = [3, 0]
        
    conn = get_db()
    c = conn.cursor()
    c.execute("""
    SELECT cf.id, cf.nome, cf.valor, cf.dia_vencimento, cf.dias_aviso, COALESCE(cfs.pago, 0) as pago
    FROM contas_fixas cf
    LEFT JOIN contas_fixas_status cfs ON cf.id = cfs.conta_fixa_id AND cfs.mes_ref = ?
    WHERE cf.ativo = 1
    """, (mes_ref,))
    bills = c.fetchall()

    # Formas de pagamento do tipo crédito para lembrete de fatura
    c.execute("""
    SELECT id, nome, dia_vencimento
    FROM cartoes
    WHERE tipo = 'credito' AND ativo = 1 AND dia_vencimento IS NOT NULL
    """)
    credit_cards = c.fetchall()

    alerts = []
    # 1. Alertas de contas fixas
    for b in bills:
        if b['pago'] == 1:
            continue
        venc = b['dia_vencimento']
        diff = venc - dia_atual

        aviso_lista = dias_aviso_padrao
        if b['dias_aviso']:
            try:
                aviso_lista = [int(x.strip()) for x in str(b['dias_aviso']).split(',') if x.strip()]
            except Exception:
                aviso_lista = dias_aviso_padrao

        if diff in aviso_lista:
            if diff == 0:
                msg = f"Conta fixa '{b['nome']}' (R$ {b['valor']:.2f}) vence HOJE (dia {venc})!"
            else:
                msg = f"Conta fixa '{b['nome']}' (R$ {b['valor']:.2f}) vence em {diff} dias (dia {venc})!"
            alerts.append({
                'id': b['id'],
                'nome': b['nome'],
                'valor': b['valor'],
                'dia_vencimento': venc,
                'dias_restantes': diff,
                'mensagem': msg,
                'tipo': 'conta_fixa'
            })

    # 2. Lembretes de vencimento de faturas de crédito
    for crt in credit_cards:
        venc = crt['dia_vencimento']
        if not venc:
            continue
        c.execute("""
        SELECT COALESCE(SUM(valor), 0.0) as total
        FROM lancamentos
        WHERE cartao_id = ? AND mes_ref = ?
        """, (crt['id'], mes_ref))
        fatura_tot = float(c.fetchone()['total'] or 0.0)
        if fatura_tot <= 0:
            continue

        diff = venc - dia_atual
        if diff in dias_aviso_padrao:
            if diff == 0:
                msg = f"Fatura de '{crt['nome']}' (R$ {fatura_tot:.2f}) vence HOJE (dia {venc:02d})!"
            else:
                msg = f"Fatura de '{crt['nome']}' (R$ {fatura_tot:.2f}) vence em {diff} dias (dia {venc:02d})!"
            alerts.append({
                'id': 900000 + crt['id'],
                'nome': f"Fatura {crt['nome']}",
                'valor': fatura_tot,
                'dia_vencimento': venc,
                'dias_restantes': diff,
                'mensagem': msg,
                'tipo': 'fatura_credito'
            })

    conn.close()
    return alerts

# HTTP Handler
class AppRequestHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        # Concise logging
        pass

    # CORS removido: o app é servido pelo mesmo servidor/origem (same-origin).
    # Não há necessidade de cabeçalhos Access-Control-Allow-*.

    def get_token(self):
        auth = self.headers.get('Authorization', '')
        if auth.startswith('Bearer '):
            return auth[7:].strip()
        # Fallback to cookie
        cookies = self.headers.get('Cookie', '')
        for c in cookies.split(';'):
            if 'token=' in c:
                return c.split('token=')[1].strip()
        return None

    def is_authenticated(self):
        token = self.get_token()
        if not token:
            return False
        conn = get_db()
        c = conn.cursor()
        c.execute("SELECT expires_at FROM sessions WHERE token = ?", (token,))
        row = c.fetchone()
        conn.close()
        if not row:
            return False
        exp = datetime.fromisoformat(row['expires_at'])
        if datetime.now() > exp:
            return False
        return True

    def end_headers(self):
        if getattr(self, '_pending_app_secret_cookie', None):
            self.send_header(
                'Set-Cookie',
                f"app_secret={self._pending_app_secret_cookie}; Path=/; HttpOnly; SameSite=Lax"
            )
            self._pending_app_secret_cookie = None
        super().end_headers()

    def verify_app_secret(self):
        """Exige segredo de sessão (header, query ?secret= ou cookie) quando APP_SECRET está definido."""
        if not APP_SECRET:
            return True
        header_secret = self.headers.get('X-App-Secret', '').strip()
        if header_secret and hmac.compare_digest(header_secret, APP_SECRET):
            return True
        parsed = urllib.parse.urlparse(self.path)
        query = urllib.parse.parse_qs(parsed.query)
        query_secret = (query.get('secret') or [''])[0].strip()
        if query_secret and hmac.compare_digest(query_secret, APP_SECRET):
            self._pending_app_secret_cookie = APP_SECRET
            return True
        cookies = self.headers.get('Cookie', '')
        for c in cookies.split(';'):
            c = c.strip()
            if c.startswith('app_secret='):
                cookie_secret = c[len('app_secret='):].strip()
                if cookie_secret and hmac.compare_digest(cookie_secret, APP_SECRET):
                    return True
        return False

    def send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_body_json(self):
        length = int(self.headers.get('Content-Length', 0))
        if length == 0:
            return {}
        raw = self.rfile.read(length).decode('utf-8')
        try:
            return json.loads(raw)
        except Exception:
            return {}

    def serve_static(self, rel_path):
        if rel_path == '' or rel_path == '/':
            rel_path = 'index.html'
        if rel_path.startswith('/'):
            rel_path = rel_path[1:]
            
        full_path = os.path.normpath(os.path.join(STATIC_DIR, rel_path))
        if not full_path.startswith(STATIC_DIR) or not os.path.isfile(full_path):
            # Fallback to index.html for SPA client-side routing
            full_path = os.path.join(STATIC_DIR, 'index.html')
            
        mime, _ = mimetypes.guess_type(full_path)
        if not mime:
            if full_path.endswith('.js'): mime = 'application/javascript'
            elif full_path.endswith('.css'): mime = 'text/css'
            elif full_path.endswith('.json'): mime = 'application/json'
            elif full_path.endswith('.svg'): mime = 'image/svg+xml'
            elif full_path.endswith('.ico'): mime = 'image/x-icon'
            else: mime = 'text/html'
            
        try:
            with open(full_path, 'rb') as f:
                content = f.read()
            self.send_response(200)
            self.send_header('Content-Type', mime + ('; charset=utf-8' if 'text' in mime or 'json' in mime or 'javascript' in mime else ''))
            self.send_header('Content-Length', str(len(content)))
            self.send_header('Cache-Control', 'no-cache' if rel_path.endswith('.html') else 'public, max-age=3600')
            self.end_headers()
            self.wfile.write(content)
        except Exception as e:
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b'404 Not Found')

    def do_GET(self):
        if not self.verify_app_secret():
            return self.send_json({'error': 'Acesso negado: segredo inválido.'}, 403)
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)

        # Static assets
        if not path.startswith('/api/'):
            return self.serve_static(path)

        # Public endpoints
        if path == '/api/auth/status':
            return self.send_json({'authenticated': self.is_authenticated()})

        if path == '/api/setup/status':
            return self.send_json({'setup_complete': is_setup_complete()})

        # Protected endpoints below
        if not self.is_authenticated():
            return self.send_json({'error': 'Não autorizado. Faça login.'}, 401)

        conn = get_db()
        c = conn.cursor()

        # 1. Configurações gerais / Usuário
        if path == '/api/auth/me':
            conn.close()
            cfgs = get_app_config()
            provider = cfgs.get('email_provider', 'smtp')
            email_configured = bool(
                (provider == 'resend' and cfgs.get('resend_api_key')) or
                (cfgs.get('smtp_host') and cfgs.get('smtp_user') and cfgs.get('smtp_pass'))
            )
            safe_cfg = {
                'email': cfgs.get('admin_email', ''),
                'smtp_host': cfgs.get('smtp_host', ''),
                'smtp_port': cfgs.get('smtp_port', '587'),
                'smtp_user': cfgs.get('smtp_user', ''),
                'smtp_ssl': str(cfgs.get('smtp_ssl', '0')) == '1',
                'has_smtp_pass': bool(cfgs.get('smtp_pass')),
                'email_provider': provider,
                'has_resend_key': bool(cfgs.get('resend_api_key')),
                'email_configured': email_configured,
                'last_email_test_at': cfgs.get('last_email_test_at', ''),
                'dias_aviso_vencimento': cfgs.get('dias_aviso_vencimento', '3,0'),
                'dia_pagamento_fatura': cfgs.get('dia_pagamento_fatura', ''),
                'meta_reserva': float(cfgs.get('meta_reserva', 1000.00)),
                'alerta_meta_debito': str(cfgs.get('alerta_meta_debito', '1')) == '1'
            }
            return self.send_json(safe_cfg)

        # 2. Lista de meses disponíveis
        elif path == '/api/meses':
            c.execute("SELECT key, value FROM config WHERE key IN ('renda_padrao', 'limite_padrao')")
            cfg_defaults = {row['key']: row['value'] for row in c.fetchall()}
            default_renda = float(cfg_defaults.get('renda_padrao') or 0.0)
            default_limite = float(cfg_defaults.get('limite_padrao') or 0.0)

            c.execute("""
            SELECT DISTINCT mes_ref FROM (
                SELECT mes_ref FROM meses
                UNION
                SELECT mes_ref FROM lancamentos
            )
            WHERE mes_ref IS NOT NULL AND mes_ref != ''
            ORDER BY mes_ref DESC
            """)
            meses_rows = c.fetchall()
            meses_list = []
            for r in meses_rows:
                m_ref = r['mes_ref']
                c.execute("SELECT renda_fixa, limite_gastos FROM meses WHERE mes_ref = ?", (m_ref,))
                m_info = c.fetchone()
                if m_info:
                    renda_fixa = float(m_info['renda_fixa'] or 0.0)
                    limite_gastos = float(m_info['limite_gastos'] or 0.0)
                else:
                    renda_fixa = default_renda
                    limite_gastos = default_limite

                # Subtotal gastos
                c.execute("SELECT ROUND(SUM(valor), 2) FROM lancamentos WHERE mes_ref = ?", (m_ref,))
                total_gastos = c.fetchone()[0] or 0.0
                # Extra income
                c.execute("SELECT ROUND(SUM(valor), 2) FROM rendas_extras WHERE mes_ref = ?", (m_ref,))
                total_extras = c.fetchone()[0] or 0.0
                # Count review items
                c.execute("SELECT COUNT(*) FROM lancamentos WHERE mes_ref = ? AND revisar = 1", (m_ref,))
                qtd_revisar = c.fetchone()[0]
                
                meses_list.append({
                    'mes_ref': m_ref,
                    'renda_fixa': renda_fixa,
                    'limite_gastos': limite_gastos,
                    'total_gastos': float(total_gastos),
                    'total_extras': float(total_extras),
                    'qtd_revisar': qtd_revisar
                })
            conn.close()
            return self.send_json(meses_list)

        # 3. Detalhes completos de um mês específico (exceto rotas de exportação de relatório)
        elif path.startswith('/api/mes/') and path not in ['/api/mes/pdf', '/api/mes/xlsx']:
            m_ref = path.split('/api/mes/')[1].split('/')[0]
            
            # Month config
            c.execute("SELECT renda_fixa, limite_gastos FROM meses WHERE mes_ref = ?", (m_ref,))
            m_row = c.fetchone()
            renda_fixa = float(m_row['renda_fixa']) if m_row else 0.0
            limite_gastos = float(m_row['limite_gastos']) if m_row else 0.0

            # Categorias
            c.execute("SELECT id, nome, cor, icone, descricao_livre, ordem FROM categorias WHERE ativo = 1 ORDER BY ordem ASC, nome ASC")
            categorias = [dict(r) for r in c.fetchall()]

            # Limites por categoria no mês
            c.execute("SELECT categoria_id, limite FROM limites_categoria WHERE mes_ref = ?", (m_ref,))
            cat_limits = {r['categoria_id']: float(r['limite']) for r in c.fetchall() if r['limite'] is not None}

            # Formas de Pagamento (Cartões / Outros)
            c.execute("SELECT id, nome, tipo, cor, dia_fechamento, dia_vencimento, limite FROM cartoes WHERE ativo = 1 ORDER BY id ASC")
            cartoes = [dict(r) for r in c.fetchall()]
            cartao_map = {r['id']: r for r in cartoes}

            # Lançamentos do mês
            c.execute("""
            SELECT l.id, l.mes_ref, l.data_compra, l.categoria_id, l.cartao_id, l.valor, l.descricao,
                   l.parcelado, l.parcela_atual, l.total_parcelas, l.grupo_parcela_id, l.revisar, l.revisar_motivo,
                   c.nome as categoria_nome, c.cor as categoria_cor,
                   crt.nome as cartao_nome, crt.tipo as cartao_tipo
            FROM lancamentos l
            JOIN categorias c ON l.categoria_id = c.id
            JOIN cartoes crt ON l.cartao_id = crt.id
            WHERE l.mes_ref = ?
            ORDER BY l.data_compra ASC, l.id ASC
            """, (m_ref,))
            lancamentos = [dict(r) for r in c.fetchall()]

            # Contagem de parcelas restantes por grupo_parcela_id
            grupo_counts = {}
            grupo_ids = list({l['grupo_parcela_id'] for l in lancamentos if l.get('grupo_parcela_id')})
            if grupo_ids:
                placeholders = ','.join(['?'] * len(grupo_ids))
                c.execute(
                    f"SELECT grupo_parcela_id, COUNT(*) as cnt FROM lancamentos WHERE grupo_parcela_id IN ({placeholders}) GROUP BY grupo_parcela_id",
                    grupo_ids,
                )
                for r in c.fetchall():
                    grupo_counts[r['grupo_parcela_id']] = r['cnt']
            for l in lancamentos:
                gid = l.get('grupo_parcela_id')
                l['grupo_parcelas_count'] = grupo_counts.get(gid, 1) if gid else 1

            # Group lancamentos by category
            por_categoria = {}
            for cat in categorias:
                por_categoria[cat['id']] = {
                    'categoria': cat,
                    'limite': cat_limits.get(cat['id'], None),
                    'total': 0.0,
                    'itens': []
                }

            # Subtotais por cartão
            por_cartao = {crt['id']: {'cartao': crt, 'total': 0.0, 'qtd': 0} for crt in cartoes}

            total_gastos = 0.0
            for l in lancamentos:
                cid = l['categoria_id']
                crd_id = l['cartao_id']
                val = float(l['valor'])
                total_gastos += val

                if cid in por_categoria:
                    por_categoria[cid]['total'] += val
                    por_categoria[cid]['itens'].append(l)
                else:
                    # Category may have been deactivated
                    por_categoria[cid] = {
                        'categoria': {'id': cid, 'nome': l['categoria_nome'], 'cor': l['categoria_cor']},
                        'limite': None,
                        'total': val,
                        'itens': [l]
                    }

                if crd_id in por_cartao:
                    por_cartao[crd_id]['total'] += val
                    por_cartao[crd_id]['qtd'] += 1

            # Round category totals
            for cid in por_categoria:
                por_categoria[cid]['total'] = round(por_categoria[cid]['total'], 2)
            for crd_id in por_cartao:
                por_cartao[crd_id]['total'] = round(por_cartao[crd_id]['total'], 2)

            # Rendas Extras
            c.execute("SELECT id, mes_ref, data, origem, valor, descricao FROM rendas_extras WHERE mes_ref = ? ORDER BY data ASC", (m_ref,))
            rendas_extras = [dict(r) for r in c.fetchall()]
            total_extras = round(sum(float(r['valor']) for r in rendas_extras), 2)
            total_renda = round(renda_fixa + total_extras, 2)

            # Contas Fixas
            c.execute("""
            SELECT cf.id, cf.nome, cf.valor, cf.dia_vencimento,
                   COALESCE(cfs.pago, 0) as pago, cfs.data_pagamento, cfs.valor_pago
            FROM contas_fixas cf
            LEFT JOIN contas_fixas_status cfs ON cf.id = cfs.conta_fixa_id AND cfs.mes_ref = ?
            WHERE cf.ativo = 1
            ORDER BY cf.dia_vencimento ASC
            """, (m_ref,))
            contas_fixas = [dict(r) for r in c.fetchall()]
            total_contas_fixas = round(sum(float(r['valor']) for r in contas_fixas), 2)
            total_contas_fixas_pagas = round(sum(float(r['valor']) for r in contas_fixas if r['pago'] == 1), 2)

            # Reserva no mês
            c.execute("SELECT id, mes_ref, data, tipo, valor, descricao FROM reserva_movimentacoes WHERE mes_ref = ? ORDER BY data ASC", (m_ref,))
            reserva_movs = [dict(r) for r in c.fetchall()]
            depositos_reserva = round(sum(float(r['valor']) for r in reserva_movs if r['tipo'] == 'deposito'), 2)
            retiradas_reserva = round(sum(float(r['valor']) for r in reserva_movs if r['tipo'] == 'retirada'), 2)
            aporte_liquido_reserva = round(depositos_reserva - retiradas_reserva, 2)

            # Total reserva acumulada geral
            c.execute("SELECT tipo, ROUND(SUM(valor), 2) as tot FROM reserva_movimentacoes GROUP BY tipo")
            res_tot_map = {r['tipo']: float(r['tot']) for r in c.fetchall()}
            saldo_acumulado_reserva = round(res_tot_map.get('deposito', 0.0) - res_tot_map.get('retirada', 0.0), 2)

            c.execute("SELECT value FROM config WHERE key = 'meta_reserva'")
            meta_res_row = c.fetchone()
            meta_reserva = float(meta_res_row['value']) if meta_res_row else 1000.00

            # Parcelas no mês
            parcelas_do_mes = [l for l in lancamentos if l['parcelado'] == 1]

            # Saldo restante disponível
            # Total Renda - Gastos Totais (consumo) - Contas Fixas - Aporte Líquido Reserva
            saldo_restante = round(total_renda - total_gastos - total_contas_fixas - aporte_liquido_reserva, 2)
            
            # Limite e status
            total_gastos = round(total_gastos, 2)
            limite_percent = round((total_gastos / limite_gastos * 100), 1) if limite_gastos > 0 else 0
            limite_restante = round(limite_gastos - total_gastos, 2)

            conn.close()

            response_data = {
                'mes_ref': m_ref,
                'renda_fixa': renda_fixa,
                'rendas_extras': rendas_extras,
                'total_extras': total_extras,
                'total_renda': total_renda,
                'total_gastos': total_gastos,
                'limite_gastos': limite_gastos,
                'limite_restante': limite_restante,
                'limite_percent': limite_percent,
                'saldo_restante': saldo_restante,
                'contas_fixas': contas_fixas,
                'total_contas_fixas': total_contas_fixas,
                'total_contas_fixas_pagas': total_contas_fixas_pagas,
                'parcelas_do_mes': parcelas_do_mes,
                'reserva': {
                    'movimentacoes': reserva_movs,
                    'depositos_mes': depositos_reserva,
                    'retiradas_mes': retiradas_reserva,
                    'aporte_liquido': aporte_liquido_reserva,
                    'saldo_acumulado': saldo_acumulado_reserva,
                    'meta': meta_reserva
                },
                'categorias': categorias,
                'por_categoria': list(por_categoria.values()),
                'por_cartao': list(por_cartao.values())
            }
            return self.send_json(response_data)

        # 4. Categorias
        elif path == '/api/categorias':
            c.execute("SELECT id, nome, cor, icone, descricao_livre, ordem, ativo FROM categorias ORDER BY ordem ASC, nome ASC")
            rows = [dict(r) for r in c.fetchall()]
            conn.close()
            return self.send_json(rows)

        # 5. Formas de Pagamento (Cartões / Outros)
        elif path in ('/api/cartoes', '/api/formas-pagamento'):
            c.execute("SELECT id, nome, tipo, cor, dia_fechamento, dia_vencimento, limite, ativo FROM cartoes ORDER BY ativo DESC, id ASC")
            rows = [dict(r) for r in c.fetchall()]
            conn.close()
            return self.send_json(rows)

        # 6. Contas Fixas
        elif path == '/api/contas-fixas':
            c.execute("SELECT id, nome, valor, dia_vencimento, dias_aviso, ativo FROM contas_fixas ORDER BY dia_vencimento ASC")
            rows = [dict(r) for r in c.fetchall()]
            conn.close()
            return self.send_json(rows)

        # 6b. Compras Futuras
        elif path == '/api/compras-futuras':
            c.execute("""
            SELECT id, nome, valor_estimado, link, mes_previsto, prioridade, observacao,
                   comprado, valor_final, data_compra, lancamento_id, criado_em, comprado_em
            FROM compras_futuras
            ORDER BY comprado ASC,
                     CASE WHEN COALESCE(mes_previsto, '') = '' THEN 1 ELSE 0 END,
                     mes_previsto ASC,
                     id DESC
            """)
            rows = [dict(r) for r in c.fetchall()]
            pendentes = [r for r in rows if not r['comprado']]
            comprados = [r for r in rows if r['comprado']]
            total_pendente = round(sum(float(r['valor_estimado'] or 0) for r in pendentes), 2)

            por_mes = {}
            for r in pendentes:
                m = (r.get('mes_previsto') or '').strip()
                por_mes[m] = round(por_mes.get(m, 0.0) + float(r['valor_estimado'] or 0), 2)

            totais_por_mes = [
                {'mes_previsto': m, 'total': t}
                for m, t in sorted(por_mes.items(), key=lambda kv: (1 if kv[0] == '' else 0, kv[0]))
            ]
            conn.close()
            return self.send_json({
                'pendentes': pendentes,
                'comprados': comprados,
                'total_pendente': total_pendente,
                'totais_por_mes': totais_por_mes
            })

        # 7. Dívidas (Meta: Quitar dívidas)
        elif path == '/api/dividas':
            c.execute("""
            SELECT d.id, d.credor, d.valor_total, d.valor_pago, d.descricao, d.status, d.criado_em,
                   ROUND(d.valor_total - d.valor_pago, 2) as saldo_devedor,
                   ROUND((d.valor_pago / d.valor_total) * 100, 1) as percentual_pago
            FROM dividas d
            ORDER BY d.status ASC, d.id ASC
            """)
            dividas = [dict(r) for r in c.fetchall()]
            for d in dividas:
                c.execute("SELECT id, mes_ref, data, valor, observacao FROM dividas_pagamentos WHERE divida_id = ? ORDER BY data DESC", (d['id'],))
                d['pagamentos'] = [dict(p) for p in c.fetchall()]
            conn.close()
            return self.send_json(dividas)

        # 8. Reserva Financeira
        elif path == '/api/reserva':
            c.execute("SELECT id, mes_ref, data, tipo, valor, descricao FROM reserva_movimentacoes ORDER BY data DESC, id DESC")
            movs = [dict(r) for r in c.fetchall()]
            c.execute("SELECT tipo, ROUND(SUM(valor), 2) as tot FROM reserva_movimentacoes GROUP BY tipo")
            tots = {r['tipo']: float(r['tot']) for r in c.fetchall()}
            saldo = round(tots.get('deposito', 0.0) - tots.get('retirada', 0.0), 2)
            c.execute("SELECT value FROM config WHERE key = 'meta_reserva'")
            meta_row = c.fetchone()
            meta = float(meta_row['value']) if meta_row else 1000.00
            conn.close()
            return self.send_json({
                'saldo': saldo,
                'meta': meta,
                'percentual': round((saldo / meta * 100), 1) if meta > 0 else 0,
                'movimentacoes': movs
            })

        # 9. Lembretes e Contas Vencendo (Popup e checagem)
        elif path == '/api/lembretes/check':
            alerts = check_due_bills()
            conn.close()
            return self.send_json({'alertas': alerts})

        # 10. Estatísticas completas
        elif path == '/api/estatisticas':
            # Meses para comparar
            c.execute("SELECT DISTINCT mes_ref FROM lancamentos ORDER BY mes_ref ASC")
            all_months = [r['mes_ref'] for r in c.fetchall()]

            stats_por_mes = {}
            for m in all_months:
                # Total
                c.execute("SELECT ROUND(SUM(valor), 2), COUNT(*) FROM lancamentos WHERE mes_ref = ?", (m,))
                tot_row = c.fetchone()
                tot_gasto = float(tot_row[0] or 0.0)
                qtd_total = int(tot_row[1] or 0)

                # Por categoria
                c.execute("""
                SELECT c.nome, c.cor, ROUND(SUM(l.valor), 2) as total, COUNT(*) as qtd,
                       ROUND(AVG(l.valor), 2) as ticket_medio
                FROM lancamentos l
                JOIN categorias c ON l.categoria_id = c.id
                WHERE l.mes_ref = ?
                GROUP BY c.id
                ORDER BY total DESC
                """, (m,))
                cats = [dict(r) for r in c.fetchall()]
                for cat in cats:
                    cat['percentual'] = round((cat['total'] / tot_gasto * 100), 1) if tot_gasto > 0 else 0

                # Por cartão
                c.execute("""
                SELECT crt.nome, crt.tipo, crt.cor, ROUND(SUM(l.valor), 2) as total, COUNT(*) as qtd
                FROM lancamentos l
                JOIN cartoes crt ON l.cartao_id = crt.id
                WHERE l.mes_ref = ?
                GROUP BY crt.id
                ORDER BY total DESC
                """, (m,))
                cards = [dict(r) for r in c.fetchall()]

                # Por dia
                c.execute("""
                SELECT data_compra, ROUND(SUM(valor), 2) as total, COUNT(*) as qtd
                FROM lancamentos
                WHERE mes_ref = ? AND data_compra IS NOT NULL
                GROUP BY data_compra
                ORDER BY data_compra ASC
                """, (m,))
                dias = [dict(r) for r in c.fetchall()]

                stats_por_mes[m] = {
                    'mes_ref': m,
                    'total_gasto': tot_gasto,
                    'qtd_total': qtd_total,
                    'ticket_medio_geral': round(tot_gasto / qtd_total, 2) if qtd_total > 0 else 0,
                    'categorias': cats,
                    'cartoes': cards,
                    'dias': dias
                }

            # Categoria que mais cresceu em relação ao mês anterior
            crescimento_destaque = None
            if len(all_months) >= 2:
                m_atual = all_months[-1]
                m_anterior = all_months[-2]
                cats_atual = {c['nome']: c['total'] for c in stats_por_mes[m_atual]['categorias']}
                cats_anterior = {c['nome']: c['total'] for c in stats_por_mes[m_anterior]['categorias']}
                
                maior_dif = -999999.0
                destaque_info = None
                for cat_nome, val_atual in cats_atual.items():
                    val_ant = cats_anterior.get(cat_nome, 0.0)
                    dif = val_atual - val_ant
                    perc_dif = round(((dif / val_ant) * 100), 1) if val_ant > 0 else 100.0
                    if dif > maior_dif and dif > 0:
                        maior_dif = dif
                        destaque_info = {
                            'categoria': cat_nome,
                            'mes_atual': m_atual,
                            'mes_anterior': m_anterior,
                            'valor_atual': val_atual,
                            'valor_anterior': val_ant,
                            'diferenca': round(dif, 2),
                            'percentual_crescimento': perc_dif
                        }
                crescimento_destaque = destaque_info

            conn.close()
            return self.send_json({
                'meses': all_months,
                'stats_por_mes': stats_por_mes,
                'categoria_que_mais_cresceu': crescimento_destaque
            })

        # 11. Exportar CSV
        elif path == '/api/export/csv':
            c.execute("""
            SELECT l.id, l.mes_ref, COALESCE(l.data_compra, '') as data_compra,
                   c.nome as categoria, crt.nome as cartao, crt.tipo as tipo_cartao,
                   l.valor, COALESCE(l.descricao, '') as descricao,
                   l.parcelado, l.parcela_atual, l.total_parcelas, l.revisar, COALESCE(l.revisar_motivo, '') as revisar_motivo
            FROM lancamentos l
            JOIN categorias c ON l.categoria_id = c.id
            JOIN cartoes crt ON l.cartao_id = crt.id
            ORDER BY l.mes_ref DESC, l.data_compra ASC, l.id ASC
            """)
            rows = c.fetchall()
            conn.close()
            
            # UTF-8 BOM for Excel compatibility
            csv_lines = ["\ufeffID;Mês de Referência;Data da Compra;Categoria;Cartão;Tipo do Cartão;Valor (R$);Descrição;Parcelado;Parcela;Total Parcelas;Revisar;Motivo Revisão"]
            for r in rows:
                val_str = f"{r['valor']:.2f}".replace('.', ',')
                desc = r['descricao'].replace(';', ' ')
                motivo = r['revisar_motivo'].replace(';', ' ')
                csv_lines.append(f"{r['id']};{r['mes_ref']};{r['data_compra']};{r['categoria']};{r['cartao']};{r['tipo_cartao']};{val_str};{desc};{r['parcelado']};{r['parcela_atual']};{r['total_parcelas']};{r['revisar']};{motivo}")
            csv_data = "\r\n".join(csv_lines).encode('utf-8')
            
            self.send_response(200)
            self.send_header('Content-Type', 'text/csv; charset=utf-8')
            self.send_header('Content-Disposition', 'attachment; filename="minhas_financas_export.csv"')
            self.send_header('Content-Length', str(len(csv_data)))
            self.end_headers()
            return self.wfile.write(csv_data)

        # 11.1 Fatura do Cartão em PDF
        elif path == '/api/fatura/pdf':
            if not reports:
                conn.close()
                return self.send_json({'error': 'Módulo de relatórios não disponível.'}, 500)
            card_id_param = query.get('cartao_id') or query.get('card_id') or [1]
            card_id = int(card_id_param[0])
            mes_ref = query.get('mes_ref', [None])[0]
            data_ini = query.get('data_ini', [None])[0]
            data_fim = query.get('data_fim', [None])[0]
            label = query.get('periodo_label', [None])[0]

            try:
                pdf_bytes, _ = reports.generate_fatura_pdf(
                    conn, card_id=card_id, mes_ref=mes_ref,
                    data_ini=data_ini, data_fim=data_fim, custom_period_label=label
                )
                conn.close()
                filename = f"fatura_cartao_{card_id}_{mes_ref or 'periodo'}.pdf"
                self.send_response(200)
                self.send_header('Content-Type', 'application/pdf')
                self.send_header('Content-Disposition', f'attachment; filename="{filename}"')
                self.send_header('Content-Length', str(len(pdf_bytes)))
                self.end_headers()
                return self.wfile.write(pdf_bytes)
            except Exception as e:
                conn.close()
                return self.send_json({'error': f'Erro ao gerar PDF da fatura: {str(e)}'}, 500)

        # 11.2 Resumo da Fatura para WhatsApp
        elif path == '/api/fatura/whatsapp':
            if not reports:
                conn.close()
                return self.send_json({'error': 'Módulo de relatórios não disponível.'}, 500)
            card_id_param = query.get('cartao_id') or query.get('card_id') or [1]
            card_id = int(card_id_param[0])
            mes_ref = query.get('mes_ref', [None])[0]
            data_ini = query.get('data_ini', [None])[0]
            data_fim = query.get('data_fim', [None])[0]
            label = query.get('periodo_label', [None])[0]

            try:
                text = reports.build_whatsapp_summary(
                    conn, card_id=card_id, mes_ref=mes_ref,
                    data_ini=data_ini, data_fim=data_fim, custom_period_label=label
                )
                conn.close()
                return self.send_json({'texto': text})
            except Exception as e:
                conn.close()
                return self.send_json({'error': f'Erro ao gerar resumo: {str(e)}'}, 500)

        # 11.3 Relatório Completo do Mês em PDF
        elif path == '/api/mes/pdf':
            if not reports:
                conn.close()
                return self.send_json({'error': 'Módulo de relatórios não disponível.'}, 500)
            mes_ref = query.get('mes_ref', [None])[0]
            if not mes_ref:
                conn.close()
                return self.send_json({'error': 'Parâmetro mes_ref é obrigatório.'}, 400)

            try:
                pdf_bytes, _ = reports.generate_mes_pdf(conn, mes_ref=mes_ref)
                conn.close()
                filename = f"relatorio_mes_{mes_ref}.pdf"
                self.send_response(200)
                self.send_header('Content-Type', 'application/pdf')
                self.send_header('Content-Disposition', f'attachment; filename="{filename}"')
                self.send_header('Content-Length', str(len(pdf_bytes)))
                self.end_headers()
                return self.wfile.write(pdf_bytes)
            except Exception as e:
                conn.close()
                return self.send_json({'error': f'Erro ao gerar PDF do mês: {str(e)}'}, 500)

        # 11.4 Relatório Completo do Mês em XLSX
        elif path == '/api/mes/xlsx':
            if not reports:
                conn.close()
                return self.send_json({'error': 'Módulo de relatórios não disponível.'}, 500)
            mes_ref = query.get('mes_ref', [None])[0]
            if not mes_ref:
                conn.close()
                return self.send_json({'error': 'Parâmetro mes_ref é obrigatório.'}, 400)

            try:
                xlsx_bytes, _ = reports.generate_mes_xlsx(conn, mes_ref=mes_ref)
                conn.close()
                filename = f"planilha_mes_{mes_ref}.xlsx"
                self.send_response(200)
                self.send_header('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
                self.send_header('Content-Disposition', f'attachment; filename="{filename}"')
                self.send_header('Content-Length', str(len(xlsx_bytes)))
                self.end_headers()
                return self.wfile.write(xlsx_bytes)
            except Exception as e:
                conn.close()
                return self.send_json({'error': f'Erro ao gerar XLSX do mês: {str(e)}'}, 500)

        # 12. Backup completo JSON (Garantido: NUNCA inclui senhas ou chaves secretas)
        elif path == '/api/backup':
            backup = {}
            for table in ['config', 'meses', 'categorias', 'limites_categoria', 'cartoes', 'lancamentos',
                          'contas_fixas', 'contas_fixas_status', 'rendas_extras', 'dividas', 'dividas_pagamentos',
                          'reserva_movimentacoes', 'mercados', 'categorias_item', 'produtos',
                          'compras_mercado', 'compra_itens', 'compra_pagamentos']:
                c.execute(f"SELECT * FROM {table}")
                rows = [dict(r) for r in c.fetchall()]
                if table == 'config':
                    # Excluir explicitamente senhas, hashes, salts e chaves
                    sensitive_keys = {'admin_password_hash', 'admin_salt', 'smtp_pass', 'resend_api_key'}
                    rows = [r for r in rows if r.get('key') not in sensitive_keys]
                backup[table] = rows
            conn.close()
            return self.send_json(backup)

        # 13. Download direto do banco de dados SQLite (.db)
        elif path == '/api/backup/db':
            now_tag = datetime.now().strftime('%Y%m%d_%H%M%S')
            temp_db = os.path.join(BACKUP_DIR, f"financas_export_{now_tag}.db")
            try:
                src_conn = sqlite3.connect(DB_PATH)
                dst_conn = sqlite3.connect(temp_db)
                with dst_conn:
                    src_conn.backup(dst_conn)
                dst_conn.close()
                src_conn.close()

                with open(temp_db, 'rb') as f:
                    db_bytes = f.read()
                try:
                    os.remove(temp_db)
                except Exception:
                    pass
                conn.close()

                self.send_response(200)
                self.send_header('Content-Type', 'application/x-sqlite3')
                self.send_header('Content-Disposition', f'attachment; filename="financas_backup_{now_tag}.db"')
                self.send_header('Content-Length', str(len(db_bytes)))
                self.end_headers()
                return self.wfile.write(db_bytes)
            except Exception as e:
                conn.close()
                return self.send_json({'error': f'Erro ao exportar banco: {str(e)}'}, 500)

        # 14. Aba Mercado (GET)
        elif path == '/api/mercado/mercados':
            qs = urllib.parse.parse_qs(parsed.query)
            ativos_only = qs.get('ativos', ['0'])[0] == '1'
            if ativos_only:
                c.execute("SELECT id, nome, ativo, ordem, criado_em FROM mercados WHERE ativo = 1 ORDER BY ordem ASC, id ASC")
            else:
                c.execute("SELECT id, nome, ativo, ordem, criado_em FROM mercados ORDER BY ordem ASC, id ASC")
            rows = [dict(r) for r in c.fetchall()]
            conn.close()
            return self.send_json(rows)

        elif path == '/api/mercado/categorias-item':
            c.execute("SELECT id, nome, ordem FROM categorias_item ORDER BY ordem ASC, id ASC")
            rows = [dict(r) for r in c.fetchall()]
            conn.close()
            return self.send_json(rows)

        elif path == '/api/mercado/produtos':
            qs = urllib.parse.parse_qs(parsed.query)
            q = normalizar_nome_produto(qs.get('q', [''])[0])
            mercado_id_raw = qs.get('mercado_id', [None])[0]
            if q:
                c.execute("""
                SELECT p.*, cat.nome AS categoria_item_nome
                FROM produtos p
                LEFT JOIN categorias_item cat ON p.categoria_item_id = cat.id
                WHERE p.nome_normalizado LIKE ?
                ORDER BY p.nome ASC, p.medida ASC
                LIMIT 30
                """, (f"%{q}%",))
            else:
                c.execute("""
                SELECT p.*, cat.nome AS categoria_item_nome
                FROM produtos p
                LEFT JOIN categorias_item cat ON p.categoria_item_id = cat.id
                ORDER BY p.nome ASC, p.medida ASC
                LIMIT 100
                """)
            prods = [dict(r) for r in c.fetchall()]
            if mercado_id_raw and prods:
                try:
                    mid = int(mercado_id_raw)
                    pids = [p['id'] for p in prods]
                    placeholders = ','.join(['?'] * len(pids))
                    c.execute(f"""
                    SELECT ci.produto_id, ci.preco_unitario, ci.preco_centavos, cm.data_compra
                    FROM compra_itens ci
                    JOIN compras_mercado cm ON ci.compra_id = cm.id
                    WHERE cm.status = 'finalizada' AND cm.mercado_id = ? AND ci.produto_id IN ({placeholders})
                    ORDER BY cm.data_compra DESC, cm.id DESC
                    """, [mid] + pids)
                    ult_map = {}
                    for r in c.fetchall():
                        if r['produto_id'] not in ult_map:
                            ult_map[r['produto_id']] = {
                                'ultimo_preco': r['preco_unitario'],
                                'ultima_data': r['data_compra'],
                            }
                    for p in prods:
                        info = ult_map.get(p['id'])
                        p['ultimo_preco'] = info['ultimo_preco'] if info else None
                        p['ultima_data'] = info['ultima_data'] if info else None
                except ValueError:
                    pass
            conn.close()
            return self.send_json(prods)

        elif path == '/api/mercado/compras':
            qs = urllib.parse.parse_qs(parsed.query)
            status_f = qs.get('status', [''])[0]
            sql = """
            SELECT cm.*, m.nome AS mercado_nome,
                   (SELECT COUNT(*) FROM compra_itens ci WHERE ci.compra_id = cm.id) AS itens_count,
                   (SELECT COUNT(*) FROM lancamentos l WHERE l.compra_mercado_id = cm.id) AS lancamentos_count
            FROM compras_mercado cm
            JOIN mercados m ON cm.mercado_id = m.id
            """
            params = []
            if status_f in ('rascunho', 'finalizada'):
                sql += " WHERE cm.status = ?"
                params.append(status_f)
            sql += " ORDER BY cm.data_compra DESC, cm.id DESC"
            c.execute(sql, params)
            rows = [dict(r) for r in c.fetchall()]
            conn.close()
            return self.send_json(rows)

        elif path.startswith('/api/mercado/compras/'):
            try:
                cid = int(path.split('/api/mercado/compras/')[1].rstrip('/'))
            except ValueError:
                conn.close()
                return self.send_json({'error': 'ID de compra inválido.'}, 400)
            detalhes = build_compra_detalhes(c, cid)
            conn.close()
            if not detalhes:
                return self.send_json({'error': 'Compra não encontrada.'}, 404)
            return self.send_json(detalhes)

        conn.close()
        return self.send_json({'error': 'Rota não encontrada.'}, 404)

    def do_POST(self):
        if not self.verify_app_secret():
            return self.send_json({'error': 'Acesso negado: segredo inválido.'}, 403)
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        body = self.read_body_json()

        # Setup init (public, only works when setup not complete)
        if path == '/api/setup/init':
            global SETUP_CODE
            if is_setup_complete():
                return self.send_json({'error': 'Setup já concluído'}, 403)
            expected_code = ensure_setup_code()
            provided_code = str(body.get('setup_code', '') or '').strip().upper()
            if not provided_code or not secrets.compare_digest(provided_code, expected_code):
                return self.send_json({'error': 'Código de configuração inválido.'}, 403)
            setup_email = (body.get('email') or '').strip()
            setup_pass = body.get('password', '')
            setup_moeda = body.get('moeda', 'BRL')
            setup_renda = float(body.get('renda_mensal', 0.0) or 0.0)
            setup_limite = float(body.get('limite_mensal', 0.0) or 0.0)
            if not setup_email or '@' not in setup_email:
                return self.send_json({'error': 'E-mail inválido.'}, 400)
            if not is_demo_mode():
                env_admin_email = (os.environ.get('ADMIN_EMAIL') or '').strip()
                if env_admin_email and env_admin_email.lower() != setup_email.lower():
                    return self.send_json({
                        'error': (
                            f"A variável ADMIN_EMAIL no arquivo .env (ou no ambiente) está definida como '{env_admin_email}', "
                            f"que é diferente do e-mail informado ('{setup_email}'). "
                            "Remova ou comente a linha ADMIN_EMAIL no .env, ou informe o mesmo e-mail no cadastro."
                        )
                    }, 400)
            if not setup_pass or len(setup_pass) < 12:
                return self.send_json({'error': 'A senha deve ter pelo menos 12 caracteres.'}, 400)
            pwd_hash, salt = hash_password(setup_pass)
            conn_s = get_db()
            c_s = conn_s.cursor()
            c_s.execute("INSERT OR REPLACE INTO config (key, value) VALUES ('admin_password_hash', ?)", (pwd_hash,))
            c_s.execute("INSERT OR REPLACE INTO config (key, value) VALUES ('admin_salt', ?)", (salt,))
            c_s.execute("INSERT OR REPLACE INTO config (key, value) VALUES ('admin_email', ?)", (setup_email,))
            c_s.execute("INSERT OR REPLACE INTO config (key, value) VALUES ('moeda', ?)", (setup_moeda,))
            if setup_renda > 0:
                c_s.execute("INSERT OR REPLACE INTO config (key, value) VALUES ('renda_padrao', ?)", (str(setup_renda),))
            if setup_limite > 0:
                c_s.execute("INSERT OR REPLACE INTO config (key, value) VALUES ('limite_padrao', ?)", (str(setup_limite),))
            conn_s.commit()
            conn_s.close()
            SETUP_CODE = None
            return self.send_json({'ok': True, 'message': 'Configuração inicial concluída!'})

        # Public auth routes
        if path == '/api/auth/login':
            client_ip = self.client_address[0] if self.client_address else '127.0.0.1'
            conn = get_db()
            c = conn.cursor()

            # 1. Checagem de bloqueio por excesso de tentativas (Rate Limiting)
            c.execute("SELECT failed_count, locked_until FROM login_attempts WHERE identifier = ?", (client_ip,))
            attempt_row = c.fetchone()
            if attempt_row and attempt_row['locked_until']:
                try:
                    locked_until = datetime.fromisoformat(attempt_row['locked_until'])
                    if datetime.now() < locked_until:
                        diff = locked_until - datetime.now()
                        mins = max(1, int(diff.total_seconds() // 60) + 1)
                        conn.close()
                        return self.send_json({
                            'error': f'Acesso bloqueado temporariamente por excesso de tentativas. Tente novamente em {mins} minuto(s).'
                        }, 429)
                except Exception:
                    pass

            email_input = (body.get('email') or '').strip().lower()
            password_input = body.get('password', '')

            # E-mail esperado do administrador — lido do .env ou DB, sem fallback hardcoded
            app_cfg = get_app_config()
            expected_email = (app_cfg.get('admin_email') or '').strip().lower()

            if not expected_email:
                conn.close()
                return self.send_json({'error': 'E-mail de administrador não configurado. Realize a configuração inicial no app.'}, 500)

            c.execute("SELECT value FROM config WHERE key = 'admin_password_hash'")
            hash_row = c.fetchone()
            c.execute("SELECT value FROM config WHERE key = 'admin_salt'")
            salt_row = c.fetchone()

            if not hash_row or not salt_row:
                conn.close()
                return self.send_json({
                    'error': 'Configuração inicial não concluída. Acesse o app para configurar o administrador.'
                }, 500)

            # Validar e-mail e senha
            valid_email = (email_input == expected_email)
            valid_pass, needs_rehash = verify_password(password_input, salt_row['value'], hash_row['value'])

            if valid_email and valid_pass:
                # Re-hash automático se usando iterações antigas (legado 100k → 600k)
                if needs_rehash:
                    new_hash, new_salt = hash_password(password_input)
                    c.execute("INSERT OR REPLACE INTO config (key, value) VALUES ('admin_password_hash', ?)", (new_hash,))
                    c.execute("INSERT OR REPLACE INTO config (key, value) VALUES ('admin_salt', ?)", (new_salt,))
                    print("[Segurança] Hash de senha atualizado automaticamente para 600.000 iterações PBKDF2.")
                # Login com sucesso: reseta tentativas falhas
                c.execute("DELETE FROM login_attempts WHERE identifier = ?", (client_ip,))
                token = secrets.token_hex(32)
                exp = (datetime.now() + timedelta(days=60)).isoformat()
                c.execute("INSERT INTO sessions (token, created_at, expires_at) VALUES (?, ?, ?)",
                          (token, datetime.now().isoformat(), exp))
                conn.commit()
                conn.close()
                return self.send_json({'success': True, 'token': token, 'expires_at': exp})

            # Falha de login: incrementa contador de tentativas
            cur_failed = (attempt_row['failed_count'] if attempt_row else 0) + 1
            locked_until_str = None
            if cur_failed >= 5:
                locked_until_str = (datetime.now() + timedelta(minutes=15)).isoformat()
                err_msg = 'Limite de 5 tentativas incorretas excedido! Acesso bloqueado por 15 minutos.'
                status_code = 429
            else:
                restantes = 5 - cur_failed
                err_msg = f'E-mail ou senha incorretos. Você tem mais {restantes} tentativa(s) antes do bloqueio temporário.'
                status_code = 401

            c.execute("""
            INSERT INTO login_attempts (identifier, failed_count, locked_until, last_attempt)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(identifier) DO UPDATE SET
                failed_count = excluded.failed_count,
                locked_until = excluded.locked_until,
                last_attempt = excluded.last_attempt
            """, (client_ip, cur_failed, locked_until_str, datetime.now().isoformat()))
            conn.commit()
            conn.close()
            return self.send_json({'error': err_msg}, status_code)

        # Protected routes below
        if not self.is_authenticated():
            return self.send_json({'error': 'Não autorizado.'}, 401)

        conn = get_db()
        c = conn.cursor()

        # Logout
        if path == '/api/auth/logout':
            token = self.get_token()
            c.execute("DELETE FROM sessions WHERE token = ?", (token,))
            conn.commit()
            conn.close()
            return self.send_json({'success': True})

        # Alterar senha / e-mail
        elif path == '/api/auth/change-password':
            old_pass = body.get('old_password', '')
            new_pass = body.get('new_password', '')
            new_email = body.get('email', '')
            c.execute("SELECT value FROM config WHERE key = 'admin_password_hash'")
            hash_row = c.fetchone()
            c.execute("SELECT value FROM config WHERE key = 'admin_salt'")
            salt_row = c.fetchone()

            if not hash_row or not salt_row:
                conn.close()
                return self.send_json({'error': 'Credenciais não encontradas no banco.'}, 500)

            is_valid, _ = verify_password(old_pass, salt_row['value'], hash_row['value'])
            if not is_valid:
                conn.close()
                return self.send_json({'error': 'Senha atual incorreta.'}, 400)

            if new_pass:
                pwd_hash, salt = hash_password(new_pass)
                c.execute("INSERT OR REPLACE INTO config (key, value) VALUES ('admin_password_hash', ?)", (pwd_hash,))
                c.execute("INSERT OR REPLACE INTO config (key, value) VALUES ('admin_salt', ?)", (salt,))
            if new_email:
                c.execute("INSERT OR REPLACE INTO config (key, value) VALUES ('admin_email', ?)", (new_email,))
                set_env_var('ADMIN_EMAIL', new_email)
            conn.commit()
            conn.close()
            return self.send_json({'success': True, 'message': 'Credenciais atualizadas!'})

        # Configurações de e-mail, lembretes e metas
        elif path in ('/api/lembretes/config', '/api/config'):
            for k in ['admin_email', 'smtp_host', 'smtp_port', 'smtp_user', 'smtp_pass', 'smtp_ssl',
                      'resend_api_key', 'email_provider', 'dias_aviso_vencimento', 'dia_pagamento_fatura', 'meta_reserva', 'alerta_meta_debito']:
                if k in body:
                    # Não sobrescrever senhas com string vazia
                    if k in ('smtp_pass', 'resend_api_key') and not body[k]:
                        continue
                    if k == 'alerta_meta_debito':
                        val = '1' if body[k] in (1, '1', True, 'true') else '0'
                    else:
                        val = str(body[k])
                    
                    # Salvar segredos no .env fora do banco de dados SQLite
                    if k == 'smtp_pass':
                        set_env_var('SMTP_PASS', val)
                    elif k == 'resend_api_key':
                        set_env_var('RESEND_API_KEY', val)
                    elif k in ('admin_email', 'smtp_host', 'smtp_port', 'smtp_user', 'smtp_ssl', 'email_provider'):
                        env_key = {
                            'admin_email': 'ADMIN_EMAIL',
                            'smtp_host': 'SMTP_HOST',
                            'smtp_port': 'SMTP_PORT',
                            'smtp_user': 'SMTP_USER',
                            'smtp_ssl': 'SMTP_SSL',
                            'email_provider': 'EMAIL_PROVIDER'
                        }.get(k)
                        if env_key:
                            set_env_var(env_key, val)
                        c.execute("INSERT OR REPLACE INTO config (key, value) VALUES (?, ?)", (k, val))
                    else:
                        c.execute("INSERT OR REPLACE INTO config (key, value) VALUES (?, ?)", (k, val))
            conn.commit()
            conn.close()
            return self.send_json({'success': True, 'message': 'Configurações de lembretes salvas!'})

        # Disparar e-mail de teste
        elif path == '/api/lembretes/test-email':
            dest = body.get('email')
            if not dest:
                c.execute("SELECT value FROM config WHERE key = 'admin_email'")
                row = c.fetchone()
                dest = row['value'] if row else None
            if not dest:
                conn.close()
                return self.send_json({'error': 'E-mail de destino não informado.'}, 400)

            html_body = f"""
            <div style="font-family: Arial, sans-serif; padding: 20px; background-color: #f3f4f6; color: #111827;">
                <div style="max-width: 500px; margin: auto; background: white; border-radius: 8px; padding: 24px; box-shadow: 0 4px 6px -1px rgba(0,0,0,0.1);">
                    <h2 style="color: #4f46e5; margin-top: 0;">Finanças Pessoais Abertas - Lembrete de Teste</h2>
                    <p>Olá! Este é um e-mail de teste confirmando que seu sistema de lembretes está <strong>100% ativo e funcionando!</strong></p>
                    <div style="background: #eef2ff; border-left: 4px solid #4f46e5; padding: 12px; margin: 16px 0; border-radius: 4px;">
                        <strong>Status:</strong> Notificações ativadas para contas fixas.<br>
                        <strong>Data do teste:</strong> {datetime.now().strftime('%d/%m/%Y %H:%M')}
                    </div>
                    <p style="font-size: 13px; color: #6b7280;">Você receberá alertas antes dos vencimentos das suas contas configuradas no app.</p>
                </div>
            </div>
            """
            ok, msg = send_email_notification(dest, "Finanças Pessoais Abertas - Teste de Lembrete por E-mail", html_body)
            if ok:
                tested_at = datetime.now().strftime('%d/%m/%Y %H:%M')
                c.execute("INSERT OR REPLACE INTO config (key, value) VALUES ('last_email_test_at', ?)", (tested_at,))
                conn.commit()
                conn.close()
                return self.send_json({'success': True, 'message': msg, 'last_email_test_at': tested_at})
            conn.close()
            return self.send_json({'error': msg}, 500)

        # Iniciar Novo Mês (projeta contas fixas e mantém parcelas ativas)
        elif path == '/api/mes/novo':
            novo_mes = body.get('mes_ref')  # ex: '2026-12'
            if not novo_mes:
                conn.close()
                return self.send_json({'error': 'Informe o mês de referência (ex: 2026-12).'}, 400)
            
            renda_fixa = float(body.get('renda_fixa', 0.0))
            limite_gastos = float(body.get('limite_gastos', 0.0))
            
            c.execute("INSERT OR REPLACE INTO meses (mes_ref, renda_fixa, limite_gastos, criado_em) VALUES (?, ?, ?, ?)",
                      (novo_mes, renda_fixa, limite_gastos, datetime.now().isoformat()))
            conn.commit()
            conn.close()
            return self.send_json({'success': True, 'message': f'Mês {novo_mes} iniciado com sucesso!'})

        # Criar Lançamento (Despesa, Parcelado, Alerta Crédito)
        elif path == '/api/lancamentos':
            status, payload = create_lancamento_record(c, body)
            if status == 200:
                conn.commit()
            conn.close()
            return self.send_json(payload, status)

        # Compras Futuras: criar item
        elif path == '/api/compras-futuras':
            nome = str(body.get('nome', '') or '').strip()
            valor_estimado = float(body.get('valor_estimado', 0.0) or 0.0)
            link_raw = body.get('link', '')
            mes_previsto = str(body.get('mes_previsto', '') or '').strip()
            prioridade = str(body.get('prioridade', '') or '').strip().lower()
            observacao = str(body.get('observacao', '') or '').strip()

            if not nome or valor_estimado < 0:
                conn.close()
                return self.send_json({'error': 'Informe o nome e um valor estimado válido.'}, 400)

            ok_url, link_clean = sanitize_http_url(link_raw)
            if not ok_url:
                conn.close()
                return self.send_json({'error': 'Link inválido: use apenas URLs http:// ou https://.'}, 400)

            if prioridade not in ('', 'alta', 'media', 'baixa'):
                prioridade = ''

            now_str = datetime.now().isoformat()
            c.execute("""
            INSERT INTO compras_futuras (nome, valor_estimado, link, mes_previsto, prioridade, observacao, comprado, criado_em)
            VALUES (?, ?, ?, ?, ?, ?, 0, ?)
            """, (nome, round(valor_estimado, 2), link_clean, mes_previsto, prioridade, observacao, now_str))
            new_id = c.lastrowid
            conn.commit()
            conn.close()
            return self.send_json({'success': True, 'id': new_id})

        # Compras Futuras: marcar como comprado -> vira lançamento normal
        elif path.startswith('/api/compras-futuras/') and path.endswith('/comprar'):
            try:
                cf_id = int(path.split('/api/compras-futuras/')[1].split('/comprar')[0])
            except Exception:
                conn.close()
                return self.send_json({'error': 'ID inválido.'}, 400)

            c.execute("SELECT * FROM compras_futuras WHERE id = ?", (cf_id,))
            item = c.fetchone()
            if not item:
                conn.close()
                return self.send_json({'error': 'Compra futura não encontrada.'}, 404)
            if item['comprado']:
                conn.close()
                return self.send_json({'error': 'Este item já foi marcado como comprado.'}, 400)

            data_compra = body.get('data_compra') or datetime.now().strftime('%Y-%m-%d')
            mes_ref = body.get('mes_ref') or data_compra[:7]
            valor_final = float(body.get('valor_final', item['valor_estimado']) or 0.0)
            categoria_id = body.get('categoria_id')
            cartao_id = body.get('cartao_id')
            parcelado = 1 if body.get('parcelado') else 0
            total_parcelas = int(body.get('total_parcelas', 1) or 1)
            tipo_valor = body.get('tipo_valor', 'total')

            lanc_body = {
                'mes_ref': mes_ref,
                'data_compra': data_compra,
                'categoria_id': categoria_id,
                'cartao_id': cartao_id,
                'valor': valor_final,
                'descricao': item['nome'],
                'parcelado': parcelado,
                'total_parcelas': total_parcelas,
                'tipo_valor': tipo_valor,
            }
            status, payload = create_lancamento_record(c, lanc_body)
            if status != 200:
                conn.close()
                return self.send_json(payload, status)

            now_str = datetime.now().isoformat()
            c.execute("""
            UPDATE compras_futuras
            SET comprado = 1, valor_final = ?, data_compra = ?, lancamento_id = ?, comprado_em = ?
            WHERE id = ?
            """, (round(valor_final, 2), data_compra, payload.get('id'), now_str, cf_id))
            conn.commit()
            conn.close()
            return self.send_json(payload, 200)

        # Nova Categoria
        elif path == '/api/categorias':
            nome = body.get('nome', '').strip()
            cor = body.get('cor', '#4f46e5')
            icone = body.get('icone', 'tag')
            desc_livre = 1 if body.get('descricao_livre') else 0
            if not nome:
                conn.close()
                return self.send_json({'error': 'Nome da categoria é obrigatório.'}, 400)
            try:
                c.execute("INSERT INTO categorias (nome, cor, icone, descricao_livre, ativo) VALUES (?, ?, ?, ?, 1)",
                          (nome, cor, icone, desc_livre))
                cid = c.lastrowid
                conn.commit()
                conn.close()
                return self.send_json({'success': True, 'id': cid})
            except sqlite3.IntegrityError:
                conn.close()
                return self.send_json({'error': 'Categoria já existe.'}, 400)

        # Definir Limite por Categoria
        elif path.startswith('/api/categorias/') and path.endswith('/limite'):
            cid = int(path.split('/api/categorias/')[1].split('/')[0])
            mes_ref = body.get('mes_ref')
            limite = body.get('limite')
            if limite is None or limite == '' or float(limite) <= 0:
                c.execute("DELETE FROM limites_categoria WHERE categoria_id = ? AND mes_ref = ?", (cid, mes_ref))
            else:
                c.execute("INSERT OR REPLACE INTO limites_categoria (categoria_id, mes_ref, limite) VALUES (?, ?, ?)",
                          (cid, mes_ref, float(limite)))
            conn.commit()
            conn.close()
            return self.send_json({'success': True})

        # Nova Forma de Pagamento (Cartão ou Outro)
        elif path in ('/api/cartoes', '/api/formas-pagamento'):
            nome = body.get('nome', '').strip()
            tipo = body.get('tipo', 'credito').strip().lower()
            cor = body.get('cor', '#10b981')
            dia_fechamento = body.get('dia_fechamento')
            dia_vencimento = body.get('dia_vencimento')
            limite = float(body.get('limite', 0.0) or 0.0)
            if not nome:
                conn.close()
                return self.send_json({'error': 'Nome da forma de pagamento é obrigatório.'}, 400)
            c.execute("""
            INSERT INTO cartoes (nome, tipo, cor, dia_fechamento, dia_vencimento, limite, ativo)
            VALUES (?, ?, ?, ?, ?, ?, 1)
            """, (nome, tipo, cor,
                  int(dia_fechamento) if dia_fechamento not in (None, '') else None,
                  int(dia_vencimento) if dia_vencimento not in (None, '') else None,
                  limite))
            cid = c.lastrowid
            conn.commit()
            conn.close()
            return self.send_json({'success': True, 'id': cid})

        # Nova Renda Extra
        elif path == '/api/rendas':
            mes_ref = body.get('mes_ref')
            dt = body.get('data') or datetime.now().strftime('%Y-%m-%d')
            origem = body.get('origem', '').strip()
            valor = float(body.get('valor', 0.0))
            descricao = body.get('descricao', '').strip()
            if not mes_ref or not origem or valor <= 0:
                conn.close()
                return self.send_json({'error': 'Preencha mês, origem e valor da renda.'}, 400)
            c.execute("INSERT INTO rendas_extras (mes_ref, data, origem, valor, descricao) VALUES (?, ?, ?, ?, ?)",
                      (mes_ref, dt, origem, valor, descricao))
            rid = c.lastrowid
            conn.commit()
            conn.close()
            return self.send_json({'success': True, 'id': rid})

        # Atualizar Renda Fixa do Mês
        elif path.startswith('/api/mes/') and path.endswith('/renda-fixa'):
            m_ref = path.split('/api/mes/')[1].split('/')[0]
            renda_fixa = float(body.get('renda_fixa', 0.0))
            c.execute("INSERT OR REPLACE INTO meses (mes_ref, renda_fixa, limite_gastos, criado_em) VALUES (?, ?, COALESCE((SELECT limite_gastos FROM meses WHERE mes_ref = ?), 0.0), ?)",
                      (m_ref, renda_fixa, m_ref, datetime.now().isoformat()))
            conn.commit()
            conn.close()
            return self.send_json({'success': True})

        # Atualizar Limite de Gastos do Mês
        elif path.startswith('/api/mes/') and path.endswith('/limite-gastos'):
            m_ref = path.split('/api/mes/')[1].split('/')[0]
            limite_gastos = float(body.get('limite_gastos', 0.0))
            c.execute("INSERT OR REPLACE INTO meses (mes_ref, renda_fixa, limite_gastos, criado_em) VALUES (?, COALESCE((SELECT renda_fixa FROM meses WHERE mes_ref = ?), 0.0), ?, ?)",
                      (m_ref, m_ref, limite_gastos, datetime.now().isoformat()))
            conn.commit()
            conn.close()
            return self.send_json({'success': True})

        # Nova Conta Fixa
        elif path == '/api/contas-fixas':
            nome = body.get('nome', '').strip()
            valor = float(body.get('valor', 0.0))
            dia = int(body.get('dia_vencimento', 10))
            dias_aviso = str(body.get('dias_aviso', '3,0')).strip() or '3,0'
            if not nome or valor <= 0 or dia < 1 or dia > 31:
                conn.close()
                return self.send_json({'error': 'Preencha nome, valor válido e dia de vencimento (1 a 31).'}, 400)
            c.execute("INSERT INTO contas_fixas (nome, valor, dia_vencimento, dias_aviso, ativo) VALUES (?, ?, ?, ?, 1)",
                      (nome, valor, dia, dias_aviso))
            cfid = c.lastrowid
            conn.commit()
            conn.close()
            return self.send_json({'success': True, 'id': cfid})

        # Alternar status pago/pendente da conta fixa no mês
        elif path.startswith('/api/contas-fixas/') and path.endswith('/toggle'):
            cfid = int(path.split('/api/contas-fixas/')[1].split('/')[0])
            mes_ref = body.get('mes_ref')
            c.execute("SELECT pago FROM contas_fixas_status WHERE conta_fixa_id = ? AND mes_ref = ?", (cfid, mes_ref))
            status_row = c.fetchone()
            novo_status = 1 if not status_row or status_row['pago'] == 0 else 0
            hoje_str = datetime.now().strftime('%Y-%m-%d') if novo_status == 1 else None
            
            c.execute("""
            INSERT OR REPLACE INTO contas_fixas_status (conta_fixa_id, mes_ref, pago, data_pagamento, valor_pago)
            VALUES (?, ?, ?, ?, (SELECT valor FROM contas_fixas WHERE id = ?))
            """, (cfid, mes_ref, novo_status, hoje_str, cfid))
            conn.commit()
            conn.close()
            return self.send_json({'success': True, 'pago': novo_status})

        # Nova Dívida
        elif path == '/api/dividas':
            credor = body.get('credor', '').strip()
            valor_total = float(body.get('valor_total', 0.0))
            valor_pago = float(body.get('valor_pago', 0.0))
            descricao = body.get('descricao', '').strip()
            if not credor or valor_total <= 0:
                conn.close()
                return self.send_json({'error': 'Informe o credor e o valor total da dívida.'}, 400)
            c.execute("INSERT INTO dividas (credor, valor_total, valor_pago, descricao, status, criado_em) VALUES (?, ?, ?, ?, ?, ?)",
                      (credor, valor_total, valor_pago, descricao, 'quitada' if valor_pago >= valor_total else 'ativa', datetime.now().isoformat()))
            did = c.lastrowid
            conn.commit()
            conn.close()
            return self.send_json({'success': True, 'id': did})

        # Amortização / Pagamento de Dívida
        elif path.startswith('/api/dividas/') and path.endswith('/pagamento'):
            did = int(path.split('/api/dividas/')[1].split('/')[0])
            mes_ref = body.get('mes_ref', datetime.now().strftime('%Y-%m'))
            dt = body.get('data', datetime.now().strftime('%Y-%m-%d'))
            val = float(body.get('valor', 0.0))
            obs = body.get('observacao', '').strip()
            if val <= 0:
                conn.close()
                return self.send_json({'error': 'Valor de pagamento inválido.'}, 400)
            
            c.execute("INSERT INTO dividas_pagamentos (divida_id, mes_ref, data, valor, observacao) VALUES (?, ?, ?, ?, ?)",
                      (did, mes_ref, dt, val, obs))
            c.execute("UPDATE dividas SET valor_pago = ROUND(valor_pago + ?, 2) WHERE id = ?", (val, did))
            c.execute("UPDATE dividas SET status = 'quitada' WHERE id = ? AND valor_pago >= valor_total", (did,))
            conn.commit()
            conn.close()
            return self.send_json({'success': True})

        # Movimentação de Reserva (Depósito ou Retirada)
        elif path == '/api/reserva/movimentacao':
            mes_ref = body.get('mes_ref', datetime.now().strftime('%Y-%m'))
            dt = body.get('data', datetime.now().strftime('%Y-%m-%d'))
            tipo = body.get('tipo', 'deposito')
            val = float(body.get('valor', 0.0))
            desc = body.get('descricao', '').strip()
            if val <= 0 or tipo not in ('deposito', 'retirada'):
                conn.close()
                return self.send_json({'error': 'Preencha tipo e valor válido.'}, 400)
            c.execute("INSERT INTO reserva_movimentacoes (mes_ref, data, tipo, valor, descricao) VALUES (?, ?, ?, ?, ?)",
                      (mes_ref, dt, tipo, val, desc))
            conn.commit()
            conn.close()
            return self.send_json({'success': True})

        # Atualizar Meta da Reserva
        elif path == '/api/reserva/meta':
            meta = float(body.get('meta', 1000.00))
            c.execute("INSERT OR REPLACE INTO config (key, value) VALUES ('meta_reserva', ?)", (str(meta),))
            conn.commit()
            conn.close()
            return self.send_json({'success': True})

        # Restaurar Backup JSON
        elif path == '/api/restore':
            backup = body
            if not isinstance(backup, dict):
                conn.close()
                return self.send_json({'error': 'Formato de backup inválido.'}, 400)
            try:
                conn.execute("PRAGMA foreign_keys = OFF")
                order = ['compra_pagamentos', 'compra_itens', 'compras_mercado', 'produtos', 'categorias_item', 'mercados',
                         'dividas_pagamentos', 'dividas', 'reserva_movimentacoes', 'rendas_extras', 'contas_fixas_status',
                         'lancamentos', 'limites_categoria', 'contas_fixas', 'cartoes', 'categorias', 'meses', 'config']
                # Delete tables in safe order
                for table in order:
                    if table in backup:
                        if table == 'config':
                            c.execute("DELETE FROM config WHERE key NOT IN ('admin_password_hash', 'admin_salt', 'admin_email', 'smtp_pass', 'resend_api_key')")
                        else:
                            c.execute(f"DELETE FROM {table}")

                # Insert in reverse (parent first)
                insert_order = ['config', 'meses', 'categorias', 'cartoes', 'contas_fixas',
                                'limites_categoria', 'mercados', 'categorias_item', 'produtos',
                                'compras_mercado', 'compra_itens', 'compra_pagamentos',
                                'lancamentos', 'contas_fixas_status',
                                'rendas_extras', 'dividas', 'dividas_pagamentos', 'reserva_movimentacoes']
                for table in insert_order:
                    rows = backup.get(table)
                    if rows:
                        if table == 'config':
                            sensitive_keys = {'admin_password_hash', 'admin_salt', 'admin_email', 'smtp_pass', 'resend_api_key'}
                            rows = [r for r in rows if r.get('key') not in sensitive_keys]
                        if rows:
                            cols = list(rows[0].keys())
                            placeholders = ', '.join(['?'] * len(cols))
                            col_names = ', '.join(cols)
                            sql = f"INSERT INTO {table} ({col_names}) VALUES ({placeholders})"
                            for r in rows:
                                c.execute(sql, [r[k] for k in cols])
                for seed_flag in ('seed_categorias_v1', 'seed_mercados_v1', 'seed_categorias_item_v1'):
                    c.execute("INSERT OR IGNORE INTO config (key, value) VALUES (?, '1')", (seed_flag,))
                conn.commit()
                conn.execute("PRAGMA foreign_keys = ON")
                conn.close()
                return self.send_json({'success': True, 'message': 'Backup restaurado com sucesso!'})
            except Exception as e:
                conn.rollback()
                conn.execute("PRAGMA foreign_keys = ON")
                conn.close()
                return self.send_json({'error': f'Erro ao restaurar: {str(e)}'}, 500)

        # Aba Mercado (POST)
        elif path == '/api/mercado/mercados':
            nome = str(body.get('nome', '') or '').strip()
            if not nome or len(nome) > MERCADO_MAX_TEXT:
                conn.close()
                return self.send_json({'error': 'Nome do mercado inválido.'}, 400)
            ativo = 1 if body.get('ativo', 1) else 0
            try:
                ordem = int(body.get('ordem', 0) or 0)
            except (TypeError, ValueError):
                ordem = 0
            if ordem <= 0:
                c.execute("SELECT COALESCE(MAX(ordem), 0) + 1 AS prox FROM mercados")
                ordem = int(c.fetchone()['prox'])
            try:
                c.execute(
                    "INSERT INTO mercados (nome, ativo, ordem, criado_em) VALUES (?, ?, ?, ?)",
                    (nome, ativo, ordem, datetime.now().isoformat()),
                )
                mid = c.lastrowid
                conn.commit()
                conn.close()
                return self.send_json({'success': True, 'id': mid, 'nome': nome})
            except sqlite3.IntegrityError:
                conn.close()
                return self.send_json({'error': 'Já existe um mercado com este nome.'}, 400)

        elif path == '/api/mercado/categorias-item':
            nome = str(body.get('nome', '') or '').strip()
            if not nome or len(nome) > MERCADO_MAX_TEXT:
                conn.close()
                return self.send_json({'error': 'Nome da categoria de item inválido.'}, 400)
            try:
                ordem = int(body.get('ordem', 0) or 0)
            except (TypeError, ValueError):
                ordem = 0
            if ordem <= 0:
                c.execute("SELECT COALESCE(MAX(ordem), 0) + 1 AS prox FROM categorias_item")
                ordem = int(c.fetchone()['prox'])
            try:
                c.execute("INSERT INTO categorias_item (nome, ordem) VALUES (?, ?)", (nome, ordem))
                cid = c.lastrowid
                conn.commit()
                conn.close()
                return self.send_json({'success': True, 'id': cid, 'nome': nome})
            except sqlite3.IntegrityError:
                conn.close()
                return self.send_json({'error': 'Categoria de item já existe.'}, 400)

        elif path == '/api/mercado/produtos':
            try:
                prod = get_or_create_produto(
                    c,
                    body.get('nome'),
                    body.get('medida', 1),
                    body.get('unidade', 'un'),
                    body.get('categoria_item_id'),
                )
                conn.commit()
                conn.close()
                return self.send_json({'success': True, 'produto': prod})
            except ValueError as e:
                conn.close()
                return self.send_json({'error': str(e)}, 400)

        elif path == '/api/mercado/compras':
            try:
                mercado_id = int(body.get('mercado_id'))
            except (TypeError, ValueError):
                conn.close()
                return self.send_json({'error': 'Mercado inválido.'}, 400)
            c.execute("SELECT id FROM mercados WHERE id = ?", (mercado_id,))
            if not c.fetchone():
                conn.close()
                return self.send_json({'error': 'Mercado não encontrado.'}, 400)

            data_compra = str(body.get('data_compra') or date.today().isoformat()).strip()
            if not re.match(r'^\d{4}-\d{2}-\d{2}$', data_compra):
                conn.close()
                return self.send_json({'error': 'Data inválida (use YYYY-MM-DD).'}, 400)
            mes_ref = str(body.get('mes_ref') or data_compra[:7]).strip()
            observacao = str(body.get('observacao', '') or '').strip()[:300]
            now_str = datetime.now().isoformat()

            c.execute("""
            INSERT INTO compras_mercado (mercado_id, data_compra, mes_ref, status, total_centavos, total, observacao, criado_em, atualizado_em)
            VALUES (?, ?, ?, 'rascunho', 0, 0.0, ?, ?, ?)
            """, (mercado_id, data_compra, mes_ref, observacao, now_str, now_str))
            compra_id = c.lastrowid
            conn.commit()
            detalhes = build_compra_detalhes(c, compra_id)
            conn.close()
            return self.send_json({'success': True, 'id': compra_id, **detalhes})

        elif path.startswith('/api/mercado/compras/') and path.endswith('/itens'):
            try:
                compra_id = int(path.split('/api/mercado/compras/')[1].split('/itens')[0])
            except ValueError:
                conn.close()
                return self.send_json({'error': 'ID de compra inválido.'}, 400)
            c.execute("SELECT * FROM compras_mercado WHERE id = ?", (compra_id,))
            compra_row = c.fetchone()
            if not compra_row:
                conn.close()
                return self.send_json({'error': 'Compra não encontrada.'}, 404)

            try:
                qtd = round(float(body.get('quantidade', 1)), 3)
            except (TypeError, ValueError):
                conn.close()
                return self.send_json({'error': 'Quantidade inválida.'}, 400)
            if qtd <= 0:
                conn.close()
                return self.send_json({'error': 'Quantidade deve ser maior que zero.'}, 400)

            try:
                preco_centavos = to_centavos(body.get('preco_unitario', 0))
            except Exception:
                conn.close()
                return self.send_json({'error': 'Preço inválido.'}, 400)
            if preco_centavos < 0:
                conn.close()
                return self.send_json({'error': 'Preço não pode ser negativo.'}, 400)

            try:
                if body.get('produto_id'):
                    pid = int(body.get('produto_id'))
                    c.execute("SELECT * FROM produtos WHERE id = ?", (pid,))
                    prow = c.fetchone()
                    if not prow:
                        raise ValueError('Produto não encontrado.')
                else:
                    prow = get_or_create_produto(
                        c,
                        body.get('nome'),
                        body.get('medida', 1),
                        body.get('unidade', 'un'),
                        body.get('categoria_item_id'),
                    )
                    pid = prow['id']
            except (ValueError, TypeError) as e:
                conn.close()
                return self.send_json({'error': str(e)}, 400)

            total_item_cent = calcular_total_item_centavos(qtd, preco_centavos)
            c.execute("SELECT COALESCE(MAX(ordem), 0) + 1 AS prox FROM compra_itens WHERE compra_id = ?", (compra_id,))
            ordem = int(c.fetchone()['prox'])
            c.execute("""
            INSERT INTO compra_itens (compra_id, produto_id, quantidade, preco_centavos, preco_unitario, total_centavos, total_item, ordem)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (compra_id, pid, qtd, preco_centavos, round(preco_centavos / 100.0, 2), total_item_cent, round(total_item_cent / 100.0, 2), ordem))
            item_id = c.lastrowid
            recalcular_total_compra(c, compra_id)
            conn.commit()
            detalhes = build_compra_detalhes(c, compra_id)
            conn.close()
            return self.send_json({'success': True, 'item_id': item_id, **detalhes})

        elif path.startswith('/api/mercado/compras/') and path.endswith('/finalizar'):
            try:
                compra_id = int(path.split('/api/mercado/compras/')[1].split('/finalizar')[0])
            except ValueError:
                conn.close()
                return self.send_json({'error': 'ID de compra inválido.'}, 400)
            c.execute("SELECT cm.*, m.nome AS mercado_nome FROM compras_mercado cm JOIN mercados m ON cm.mercado_id = m.id WHERE cm.id = ?", (compra_id,))
            compra_row = c.fetchone()
            if not compra_row:
                conn.close()
                return self.send_json({'error': 'Compra não encontrada.'}, 404)
            if compra_row['status'] == 'finalizada':
                conn.close()
                return self.send_json({'error': 'Esta compra já foi finalizada. Use PUT para editar.'}, 400)

            st, res = aplicar_pagamentos_e_lancamentos(c, compra_row, compra_row['mercado_nome'], body.get('pagamentos'))
            if st != 200:
                conn.rollback()
                conn.close()
                return self.send_json(res, st)

            c.execute("UPDATE compras_mercado SET status = 'finalizada', atualizado_em = ? WHERE id = ?",
                      (datetime.now().isoformat(), compra_id))
            conn.commit()
            detalhes = build_compra_detalhes(c, compra_id)
            conn.close()
            return self.send_json({'success': True, 'message': 'Compra finalizada e lançada no mês!', **detalhes})

        elif path.startswith('/api/mercado/compras/') and path.endswith('/usar-como-lista'):
            try:
                orig_id = int(path.split('/api/mercado/compras/')[1].split('/usar-como-lista')[0])
            except ValueError:
                conn.close()
                return self.send_json({'error': 'ID de compra inválido.'}, 400)
            c.execute("SELECT * FROM compras_mercado WHERE id = ?", (orig_id,))
            orig = c.fetchone()
            if not orig:
                conn.close()
                return self.send_json({'error': 'Compra original não encontrada.'}, 404)

            mercado_id = int(body.get('mercado_id') or orig['mercado_id'])
            c.execute("SELECT id FROM mercados WHERE id = ?", (mercado_id,))
            if not c.fetchone():
                conn.close()
                return self.send_json({'error': 'Mercado destino não encontrado.'}, 400)

            data_compra = str(body.get('data_compra') or date.today().isoformat()).strip()
            mes_ref = str(body.get('mes_ref') or data_compra[:7]).strip()
            preco_modo = body.get('preco_modo', 'vazio')  # 'vazio' ou 'anterior'
            now_str = datetime.now().isoformat()

            c.execute("""
            INSERT INTO compras_mercado (mercado_id, data_compra, mes_ref, status, total_centavos, total, observacao, criado_em, atualizado_em)
            VALUES (?, ?, ?, 'rascunho', 0, 0.0, ?, ?, ?)
            """, (mercado_id, data_compra, mes_ref, f"Lista copiada da compra #{orig_id}", now_str, now_str))
            novo_id = c.lastrowid

            c.execute("SELECT * FROM compra_itens WHERE compra_id = ? ORDER BY ordem ASC, id ASC", (orig_id,))
            for it in c.fetchall():
                p_cent = int(it['preco_centavos']) if preco_modo == 'anterior' else 0
                t_cent = calcular_total_item_centavos(it['quantidade'], p_cent)
                c.execute("""
                INSERT INTO compra_itens (compra_id, produto_id, quantidade, preco_centavos, preco_unitario, total_centavos, total_item, ordem)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (novo_id, it['produto_id'], it['quantidade'], p_cent, round(p_cent / 100.0, 2), t_cent, round(t_cent / 100.0, 2), it['ordem']))
            recalcular_total_compra(c, novo_id)
            conn.commit()
            detalhes = build_compra_detalhes(c, novo_id)
            conn.close()
            return self.send_json({'success': True, 'id': novo_id, **detalhes})

        elif path == '/api/mercado/lista-comparar':
            itens_in = body.get('itens')
            if not isinstance(itens_in, list) or len(itens_in) == 0:
                conn.close()
                return self.send_json({'error': 'Informe pelo menos um item para comparar.'}, 400)
            try:
                resultado = comparar_lista_mercados(c, itens_in)
                conn.close()
                return self.send_json(resultado)
            except ValueError as e:
                conn.close()
                return self.send_json({'error': str(e)}, 400)

        conn.close()
        return self.send_json({'error': 'Rota POST não encontrada.'}, 404)

    def do_PUT(self):
        if not self.verify_app_secret():
            return self.send_json({'error': 'Acesso negado: segredo inválido.'}, 403)
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        body = self.read_body_json()

        if not self.is_authenticated():
            return self.send_json({'error': 'Não autorizado.'}, 401)

        conn = get_db()
        c = conn.cursor()

        # Editar Lançamento
        if path.startswith('/api/lancamentos/'):
            lid = int(path.split('/api/lancamentos/')[1])
            mes_ref = body.get('mes_ref')
            data_compra = body.get('data_compra') or None
            categoria_id = body.get('categoria_id')
            cartao_id = body.get('cartao_id')
            valor = float(body.get('valor', 0.0))
            descricao = body.get('descricao', '').strip()
            revisar = 1 if body.get('revisar') else 0
            revisar_motivo = body.get('revisar_motivo', '').strip()

            c.execute("""
            UPDATE lancamentos
            SET mes_ref = ?, data_compra = ?, categoria_id = ?, cartao_id = ?, valor = ?,
                descricao = ?, revisar = ?, revisar_motivo = ?
            WHERE id = ?
            """, (mes_ref, data_compra, categoria_id, cartao_id, valor, descricao, revisar, revisar_motivo, lid))
            conn.commit()
            conn.close()
            return self.send_json({'success': True, 'message': 'Lançamento atualizado!'})

        # Editar Categoria
        elif path.startswith('/api/categorias/'):
            cid = int(path.split('/api/categorias/')[1])
            nome = body.get('nome', '').strip()
            cor = body.get('cor', '#4f46e5')
            desc_livre = 1 if body.get('descricao_livre') else 0
            c.execute("UPDATE categorias SET nome = ?, cor = ?, descricao_livre = ? WHERE id = ?",
                      (nome, cor, desc_livre, cid))
            conn.commit()
            conn.close()
            return self.send_json({'success': True})

        # Editar Conta Fixa
        elif path.startswith('/api/contas-fixas/'):
            cfid = int(path.split('/api/contas-fixas/')[1])
            updates = []
            params = []
            if 'nome' in body:
                updates.append("nome = ?")
                params.append(str(body['nome']).strip())
            if 'valor' in body:
                updates.append("valor = ?")
                params.append(float(body['valor']))
            if 'dia_vencimento' in body:
                updates.append("dia_vencimento = ?")
                params.append(int(body['dia_vencimento']))
            if 'dias_aviso' in body:
                updates.append("dias_aviso = ?")
                params.append(str(body['dias_aviso']).strip())
            if 'ativo' in body:
                updates.append("ativo = ?")
                params.append(1 if body['ativo'] else 0)

            if updates:
                params.append(cfid)
                c.execute(f"UPDATE contas_fixas SET {', '.join(updates)} WHERE id = ?", params)
                conn.commit()
            conn.close()
            return self.send_json({'success': True})

        # Editar Forma de Pagamento (Cartão ou Outro)
        elif path.startswith('/api/cartoes/') or path.startswith('/api/formas-pagamento/'):
            prefix = '/api/cartoes/' if path.startswith('/api/cartoes/') else '/api/formas-pagamento/'
            cid = int(path.split(prefix)[1])
            updates = []
            params = []
            if 'nome' in body:
                updates.append("nome = ?")
                params.append(str(body['nome']).strip())
            if 'tipo' in body:
                updates.append("tipo = ?")
                params.append(str(body['tipo']).strip().lower())
            if 'cor' in body:
                updates.append("cor = ?")
                params.append(str(body['cor']).strip())
            if 'dia_fechamento' in body:
                df = body['dia_fechamento']
                updates.append("dia_fechamento = ?")
                params.append(int(df) if df not in (None, '') else None)
            if 'dia_vencimento' in body:
                dv = body['dia_vencimento']
                updates.append("dia_vencimento = ?")
                params.append(int(dv) if dv not in (None, '') else None)
            if 'limite' in body:
                lim = body['limite']
                updates.append("limite = ?")
                params.append(float(lim) if lim not in (None, '') else 0.0)
            if 'ativo' in body:
                updates.append("ativo = ?")
                params.append(1 if body['ativo'] else 0)

            if updates:
                params.append(cid)
                c.execute(f"UPDATE cartoes SET {', '.join(updates)} WHERE id = ?", params)
                conn.commit()
            conn.close()
            return self.send_json({'success': True})

        # Editar Dívida
        elif path.startswith('/api/dividas/'):
            did = int(path.split('/api/dividas/')[1])
            credor = body.get('credor', '').strip()
            valor_total = float(body.get('valor_total', 0.0))
            descricao = body.get('descricao', '').strip()
            c.execute("UPDATE dividas SET credor = ?, valor_total = ?, descricao = ? WHERE id = ?",
                      (credor, valor_total, descricao, did))
            conn.commit()
            conn.close()
            return self.send_json({'success': True})

        # Editar Compra Futura
        elif path.startswith('/api/compras-futuras/'):
            cf_id = int(path.split('/api/compras-futuras/')[1])
            updates = []
            params = []
            if 'nome' in body:
                nome = str(body['nome'] or '').strip()
                if not nome:
                    conn.close()
                    return self.send_json({'error': 'Nome é obrigatório.'}, 400)
                updates.append("nome = ?")
                params.append(nome)
            if 'valor_estimado' in body:
                val = float(body['valor_estimado'] or 0.0)
                if val < 0:
                    conn.close()
                    return self.send_json({'error': 'Valor estimado inválido.'}, 400)
                updates.append("valor_estimado = ?")
                params.append(round(val, 2))
            if 'link' in body:
                ok_url, link_clean = sanitize_http_url(body['link'])
                if not ok_url:
                    conn.close()
                    return self.send_json({'error': 'Link inválido: use apenas URLs http:// ou https://.'}, 400)
                updates.append("link = ?")
                params.append(link_clean)
            if 'mes_previsto' in body:
                updates.append("mes_previsto = ?")
                params.append(str(body['mes_previsto'] or '').strip())
            if 'prioridade' in body:
                prio = str(body['prioridade'] or '').strip().lower()
                updates.append("prioridade = ?")
                params.append(prio if prio in ('', 'alta', 'media', 'baixa') else '')
            if 'observacao' in body:
                updates.append("observacao = ?")
                params.append(str(body['observacao'] or '').strip())

            if updates:
                params.append(cf_id)
                c.execute(f"UPDATE compras_futuras SET {', '.join(updates)} WHERE id = ?", params)
                conn.commit()
            conn.close()
            return self.send_json({'success': True})

        # Aba Mercado (PUT)
        elif path.startswith('/api/mercado/mercados/'):
            try:
                mid = int(path.split('/api/mercado/mercados/')[1].rstrip('/'))
            except ValueError:
                conn.close()
                return self.send_json({'error': 'ID de mercado inválido.'}, 400)
            c.execute("SELECT * FROM mercados WHERE id = ?", (mid,))
            row = c.fetchone()
            if not row:
                conn.close()
                return self.send_json({'error': 'Mercado não encontrado.'}, 404)
            nome = str(body.get('nome', row['nome']) or '').strip()
            if not nome or len(nome) > MERCADO_MAX_TEXT:
                conn.close()
                return self.send_json({'error': 'Nome do mercado inválido.'}, 400)
            ativo = 1 if body.get('ativo', row['ativo']) else 0
            ordem = int(body.get('ordem', row['ordem']) or row['ordem'])
            try:
                c.execute("UPDATE mercados SET nome = ?, ativo = ?, ordem = ? WHERE id = ?", (nome, ativo, ordem, mid))
                conn.commit()
                conn.close()
                return self.send_json({'success': True})
            except sqlite3.IntegrityError:
                conn.close()
                return self.send_json({'error': 'Já existe um mercado com este nome.'}, 400)

        elif path.startswith('/api/mercado/categorias-item/'):
            try:
                cid = int(path.split('/api/mercado/categorias-item/')[1].rstrip('/'))
            except ValueError:
                conn.close()
                return self.send_json({'error': 'ID inválido.'}, 400)
            c.execute("SELECT * FROM categorias_item WHERE id = ?", (cid,))
            row = c.fetchone()
            if not row:
                conn.close()
                return self.send_json({'error': 'Categoria de item não encontrada.'}, 404)
            nome = str(body.get('nome', row['nome']) or '').strip()
            if not nome or len(nome) > MERCADO_MAX_TEXT:
                conn.close()
                return self.send_json({'error': 'Nome inválido.'}, 400)
            ordem = int(body.get('ordem', row['ordem']) or row['ordem'])
            try:
                c.execute("UPDATE categorias_item SET nome = ?, ordem = ? WHERE id = ?", (nome, ordem, cid))
                conn.commit()
                conn.close()
                return self.send_json({'success': True})
            except sqlite3.IntegrityError:
                conn.close()
                return self.send_json({'error': 'Categoria de item já existe.'}, 400)

        elif re.match(r'^/api/mercado/compras/\d+/itens/\d+$', path):
            parts = path.strip('/').split('/')
            compra_id = int(parts[3])
            item_id = int(parts[5])
            c.execute("SELECT * FROM compras_mercado WHERE id = ?", (compra_id,))
            compra_row = c.fetchone()
            if not compra_row:
                conn.close()
                return self.send_json({'error': 'Compra não encontrada.'}, 404)
            if compra_row['status'] == 'finalizada':
                conn.close()
                return self.send_json({'error': 'Compra finalizada: edite via PUT /api/mercado/compras/<id> informando os pagamentos.'}, 400)

            c.execute("SELECT * FROM compra_itens WHERE id = ? AND compra_id = ?", (item_id, compra_id))
            it_row = c.fetchone()
            if not it_row:
                conn.close()
                return self.send_json({'error': 'Item não encontrado.'}, 404)

            try:
                qtd = round(float(body.get('quantidade', it_row['quantidade'])), 3)
            except (TypeError, ValueError):
                conn.close()
                return self.send_json({'error': 'Quantidade inválida.'}, 400)
            if qtd <= 0:
                conn.close()
                return self.send_json({'error': 'Quantidade deve ser maior que zero.'}, 400)

            try:
                preco_centavos = to_centavos(body.get('preco_unitario', it_row['preco_unitario']))
            except Exception:
                conn.close()
                return self.send_json({'error': 'Preço inválido.'}, 400)
            if preco_centavos < 0:
                conn.close()
                return self.send_json({'error': 'Preço não pode ser negativo.'}, 400)

            prod_id = it_row['produto_id']
            if body.get('nome') is not None:
                try:
                    prow = get_or_create_produto(
                        c,
                        body.get('nome'),
                        body.get('medida', 1),
                        body.get('unidade', 'un'),
                        body.get('categoria_item_id'),
                    )
                    prod_id = prow['id']
                except ValueError as e:
                    conn.close()
                    return self.send_json({'error': str(e)}, 400)

            total_item_cent = calcular_total_item_centavos(qtd, preco_centavos)
            c.execute("""
            UPDATE compra_itens
            SET produto_id = ?, quantidade = ?, preco_centavos = ?, preco_unitario = ?, total_centavos = ?, total_item = ?
            WHERE id = ? AND compra_id = ?
            """, (prod_id, qtd, preco_centavos, round(preco_centavos / 100.0, 2), total_item_cent, round(total_item_cent / 100.0, 2), item_id, compra_id))
            recalcular_total_compra(c, compra_id)
            conn.commit()
            detalhes = build_compra_detalhes(c, compra_id)
            conn.close()
            return self.send_json({'success': True, **detalhes})

        elif path.startswith('/api/mercado/compras/'):
            try:
                compra_id = int(path.split('/api/mercado/compras/')[1].rstrip('/'))
            except ValueError:
                conn.close()
                return self.send_json({'error': 'ID de compra inválido.'}, 400)
            c.execute("SELECT * FROM compras_mercado WHERE id = ?", (compra_id,))
            compra_row = c.fetchone()
            if not compra_row:
                conn.close()
                return self.send_json({'error': 'Compra não encontrada.'}, 404)

            mercado_id = int(body.get('mercado_id', compra_row['mercado_id']))
            c.execute("SELECT id, nome FROM mercados WHERE id = ?", (mercado_id,))
            m_row = c.fetchone()
            if not m_row:
                conn.close()
                return self.send_json({'error': 'Mercado não encontrado.'}, 400)

            data_compra = str(body.get('data_compra', compra_row['data_compra']) or '').strip()
            if not re.match(r'^\d{4}-\d{2}-\d{2}$', data_compra):
                conn.close()
                return self.send_json({'error': 'Data inválida (use YYYY-MM-DD).'}, 400)
            mes_ref = str(body.get('mes_ref') or data_compra[:7]).strip()
            observacao = str(body.get('observacao', compra_row['observacao'] or '') or '').strip()[:300]

            try:
                c.execute("""
                UPDATE compras_mercado
                SET mercado_id = ?, data_compra = ?, mes_ref = ?, observacao = ?, atualizado_em = ?
                WHERE id = ?
                """, (mercado_id, data_compra, mes_ref, observacao, datetime.now().isoformat(), compra_id))

                if 'itens' in body and isinstance(body['itens'], list):
                    c.execute("DELETE FROM compra_itens WHERE compra_id = ?", (compra_id,))
                    for idx, it in enumerate(body['itens'], start=1):
                        qtd = round(float(it.get('quantidade', 1)), 3)
                        if qtd <= 0:
                            raise ValueError(f'Quantidade inválida no item #{idx}.')
                        preco_centavos = to_centavos(it.get('preco_unitario', 0))
                        if preco_centavos < 0:
                            raise ValueError(f'Preço inválido no item #{idx}.')
                        if it.get('produto_id'):
                            pid = int(it['produto_id'])
                            c.execute("SELECT id FROM produtos WHERE id = ?", (pid,))
                            if not c.fetchone():
                                raise ValueError(f'Produto #{pid} não encontrado.')
                        else:
                            prow = get_or_create_produto(
                                c, it.get('nome'), it.get('medida', 1), it.get('unidade', 'un'), it.get('categoria_item_id')
                            )
                            pid = prow['id']
                        t_cent = calcular_total_item_centavos(qtd, preco_centavos)
                        c.execute("""
                        INSERT INTO compra_itens (compra_id, produto_id, quantidade, preco_centavos, preco_unitario, total_centavos, total_item, ordem)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """, (compra_id, pid, qtd, preco_centavos, round(preco_centavos / 100.0, 2), t_cent, round(t_cent / 100.0, 2), idx))
                    recalcular_total_compra(c, compra_id)

                if compra_row['status'] == 'finalizada':
                    c.execute("SELECT * FROM compras_mercado WHERE id = ?", (compra_id,))
                    updated_compra = c.fetchone()
                    pagamentos_in = body.get('pagamentos')
                    if pagamentos_in is None:
                        c.execute("SELECT cartao_id, valor, parcelado, total_parcelas FROM compra_pagamentos WHERE compra_id = ?", (compra_id,))
                        pagamentos_in = [dict(r) for r in c.fetchall()]
                    st, res = aplicar_pagamentos_e_lancamentos(c, updated_compra, m_row['nome'], pagamentos_in)
                    if st != 200:
                        conn.rollback()
                        conn.close()
                        return self.send_json(res, st)

                conn.commit()
                detalhes = build_compra_detalhes(c, compra_id)
                conn.close()
                return self.send_json({'success': True, **detalhes})
            except ValueError as e:
                conn.rollback()
                conn.close()
                return self.send_json({'error': str(e)}, 400)
            except Exception as e:
                conn.rollback()
                conn.close()
                return self.send_json({'error': f'Erro ao atualizar compra: {str(e)}'}, 500)

        conn.close()
        return self.send_json({'error': 'Rota PUT não encontrada.'}, 404)

    def do_DELETE(self):
        if not self.verify_app_secret():
            return self.send_json({'error': 'Acesso negado: segredo inválido.'}, 403)
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if not self.is_authenticated():
            return self.send_json({'error': 'Não autorizado.'}, 401)

        conn = get_db()
        c = conn.cursor()

        # Excluir Lançamento (individual ou todas as parcelas do mesmo grupo)
        if path.startswith('/api/lancamentos/'):
            try:
                lid = int(path.split('/api/lancamentos/')[1].rstrip('/'))
            except ValueError:
                conn.close()
                return self.send_json({'error': 'ID de lançamento inválido.'}, 400)

            qs = urllib.parse.parse_qs(parsed.query)
            escopo = qs.get('escopo', ['single'])[0]
            apagar_grupo = (escopo == 'grupo') or (qs.get('grupo', ['0'])[0] == '1')

            c.execute("SELECT id, grupo_parcela_id FROM lancamentos WHERE id = ?", (lid,))
            row = c.fetchone()
            if not row:
                conn.close()
                return self.send_json({'error': 'Lançamento não encontrado.'}, 404)

            if apagar_grupo and row['grupo_parcela_id']:
                c.execute("DELETE FROM lancamentos WHERE grupo_parcela_id = ?", (row['grupo_parcela_id'],))
                deleted_count = c.rowcount
                msg = f'{deleted_count} parcela(s) do grupo excluída(s)!'
            else:
                c.execute("DELETE FROM lancamentos WHERE id = ?", (lid,))
                deleted_count = c.rowcount
                msg = 'Lançamento excluído!'

            conn.commit()
            conn.close()
            return self.send_json({'success': True, 'deleted_count': deleted_count, 'message': msg})

        # Excluir Renda Extra
        elif path.startswith('/api/rendas/'):
            rid = int(path.split('/api/rendas/')[1])
            c.execute("DELETE FROM rendas_extras WHERE id = ?", (rid,))
            conn.commit()
            conn.close()
            return self.send_json({'success': True})

        # Desativar Conta Fixa
        elif path.startswith('/api/contas-fixas/'):
            cfid = int(path.split('/api/contas-fixas/')[1])
            c.execute("UPDATE contas_fixas SET ativo = 0 WHERE id = ?", (cfid,))
            conn.commit()
            conn.close()
            return self.send_json({'success': True})

        # Excluir Dívida
        elif path.startswith('/api/dividas/'):
            did = int(path.split('/api/dividas/')[1])
            c.execute("DELETE FROM dividas WHERE id = ?", (did,))
            conn.commit()
            conn.close()
            return self.send_json({'success': True})

        # Excluir Categoria
        elif path.startswith('/api/categorias/'):
            cid = int(path.split('/api/categorias/')[1])
            c.execute("SELECT COUNT(*) FROM lancamentos WHERE categoria_id = ?", (cid,))
            if c.fetchone()[0] > 0:
                c.execute("UPDATE categorias SET ativo = 0 WHERE id = ?", (cid,))
            else:
                c.execute("DELETE FROM limites_categoria WHERE categoria_id = ?", (cid,))
                c.execute("DELETE FROM categorias WHERE id = ?", (cid,))
            conn.commit()
            conn.close()
            return self.send_json({'success': True, 'message': 'Categoria removida com sucesso!'})

        # Desativar Forma de Pagamento
        elif path.startswith('/api/cartoes/') or path.startswith('/api/formas-pagamento/'):
            prefix = '/api/cartoes/' if path.startswith('/api/cartoes/') else '/api/formas-pagamento/'
            cid = int(path.split(prefix)[1])
            c.execute("UPDATE cartoes SET ativo = 0 WHERE id = ?", (cid,))
            conn.commit()
            conn.close()
            return self.send_json({'success': True, 'message': 'Forma de pagamento desativada!'})

        # Excluir Compra Futura
        elif path.startswith('/api/compras-futuras/'):
            cf_id = int(path.split('/api/compras-futuras/')[1])
            c.execute("DELETE FROM compras_futuras WHERE id = ?", (cf_id,))
            conn.commit()
            conn.close()
            return self.send_json({'success': True})

        # Aba Mercado (DELETE)
        elif path.startswith('/api/mercado/mercados/'):
            try:
                mid = int(path.split('/api/mercado/mercados/')[1].rstrip('/'))
            except ValueError:
                conn.close()
                return self.send_json({'error': 'ID de mercado inválido.'}, 400)
            c.execute("SELECT COUNT(*) FROM compras_mercado WHERE mercado_id = ?", (mid,))
            if c.fetchone()[0] > 0:
                conn.close()
                return self.send_json({'error': 'Este mercado já possui compras registradas e não pode ser apagado. Desative-o se não quiser mais usá-lo.'}, 400)
            c.execute("DELETE FROM mercados WHERE id = ?", (mid,))
            if c.rowcount == 0:
                conn.close()
                return self.send_json({'error': 'Mercado não encontrado.'}, 404)
            conn.commit()
            conn.close()
            return self.send_json({'success': True})

        elif path.startswith('/api/mercado/categorias-item/'):
            try:
                cid = int(path.split('/api/mercado/categorias-item/')[1].rstrip('/'))
            except ValueError:
                conn.close()
                return self.send_json({'error': 'ID inválido.'}, 400)
            c.execute("UPDATE produtos SET categoria_item_id = NULL WHERE categoria_item_id = ?", (cid,))
            c.execute("DELETE FROM categorias_item WHERE id = ?", (cid,))
            if c.rowcount == 0:
                conn.close()
                return self.send_json({'error': 'Categoria de item não encontrada.'}, 404)
            conn.commit()
            conn.close()
            return self.send_json({'success': True})

        elif re.match(r'^/api/mercado/compras/\d+/itens/\d+$', path):
            parts = path.strip('/').split('/')
            compra_id = int(parts[3])
            item_id = int(parts[5])
            c.execute("SELECT status FROM compras_mercado WHERE id = ?", (compra_id,))
            crow = c.fetchone()
            if not crow:
                conn.close()
                return self.send_json({'error': 'Compra não encontrada.'}, 404)
            if crow['status'] == 'finalizada':
                conn.close()
                return self.send_json({'error': 'Compra finalizada: edite via PUT /api/mercado/compras/<id>.'}, 400)
            c.execute("DELETE FROM compra_itens WHERE id = ? AND compra_id = ?", (item_id, compra_id))
            if c.rowcount == 0:
                conn.close()
                return self.send_json({'error': 'Item não encontrado.'}, 404)
            recalcular_total_compra(c, compra_id)
            conn.commit()
            detalhes = build_compra_detalhes(c, compra_id)
            conn.close()
            return self.send_json({'success': True, **detalhes})

        elif path.startswith('/api/mercado/compras/'):
            try:
                compra_id = int(path.split('/api/mercado/compras/')[1].rstrip('/'))
            except ValueError:
                conn.close()
                return self.send_json({'error': 'ID de compra inválido.'}, 400)
            c.execute("SELECT id FROM compras_mercado WHERE id = ?", (compra_id,))
            if not c.fetchone():
                conn.close()
                return self.send_json({'error': 'Compra não encontrada.'}, 404)
            c.execute("DELETE FROM lancamentos WHERE compra_mercado_id = ?", (compra_id,))
            deleted_lancs = c.rowcount
            c.execute("DELETE FROM compra_pagamentos WHERE compra_id = ?", (compra_id,))
            c.execute("DELETE FROM compra_itens WHERE compra_id = ?", (compra_id,))
            c.execute("DELETE FROM compras_mercado WHERE id = ?", (compra_id,))
            conn.commit()
            conn.close()
            return self.send_json({'success': True, 'deleted_lancamentos_count': deleted_lancs})

        conn.close()
        return self.send_json({'error': 'Rota DELETE não encontrada.'}, 404)

class ThreadedHTTPServer(socketserver.ThreadingMixIn, HTTPServer):
    daemon_threads = True

def background_reminder_worker():
    """Verifica e envia lembretes por e-mail e executa cópia diária de backup."""
    while True:
        try:
            # 1. Executar rotina diária de backup (mantém últimos 14)
            perform_daily_backup()

            # 2. Verificar contas a vencer
            alerts = check_due_bills()
            if alerts:
                conn = get_db()
                c = conn.cursor()
                c.execute("SELECT key, value FROM config WHERE key IN ('admin_email', 'last_reminder_date')")
                cfgs = {r['key']: r['value'] for r in c.fetchall()}
                app_cfg = get_app_config()
                admin_email = app_cfg.get('admin_email') or cfgs.get('admin_email')
                last_date = cfgs.get('last_reminder_date', '')
                today_str = date.today().isoformat()
                
                # Send at most once per day
                if admin_email and last_date != today_str:
                    itens_html = "".join([
                        f"<li><strong>{html.escape(str(a['nome']))}</strong>: R$ {a['valor']:.2f} - {html.escape(str(a['mensagem']))}</li>"
                        for a in alerts
                    ])
                    email_html = f"""
                    <div style="font-family: Arial, sans-serif; padding: 20px; background-color: #f3f4f6; color: #111827;">
                        <div style="max-width: 500px; margin: auto; background: white; border-radius: 8px; padding: 24px; box-shadow: 0 4px 6px -1px rgba(0,0,0,0.1);">
                            <h2 style="color: #dc2626; margin-top: 0;">Alerta de Contas a Vencer</h2>
                            <p>Você tem contas fixas próximas do vencimento ou vencendo hoje:</p>
                            <ul style="background: #fef2f2; border-left: 4px solid #ef4444; padding: 16px 24px; border-radius: 4px; line-height: 1.6;">
                                {itens_html}
                            </ul>
                            <p style="font-size: 13px; color: #6b7280;">Acesse o app Finanças Pessoais Abertas para marcar como paga assim que quitar.</p>
                        </div>
                    </div>
                    """
                    ok, _ = send_email_notification(admin_email, "Finanças Pessoais Abertas - Lembrete de Vencimento de Conta", email_html)
                    if ok:
                        c.execute("INSERT OR REPLACE INTO config (key, value) VALUES ('last_reminder_date', ?)", (today_str,))
                        conn.commit()
                conn.close()
        except Exception as e:
            pass
        time.sleep(3600)  # Checa a cada 1 hora

def get_local_ip():
    """Descobre o IP da máquina na rede local Wi-Fi/Ethernet."""
    try:
        import socket
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.5)
        s.connect(('10.254.254.254', 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return '127.0.0.1'

def is_setup_complete():
    """Retorna True se o administrador já foi configurado (hash de senha presente no banco)."""
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT value FROM config WHERE key = 'admin_password_hash'")
    row = c.fetchone()
    conn.close()
    return row is not None

def ensure_setup_code():
    """Gera (se ainda não existir) e retorna o código aleatório válido apenas até o setup inicial."""
    global SETUP_CODE
    if SETUP_CODE is None:
        env_code = os.environ.get('APP_SETUP_CODE', '').strip().upper()
        SETUP_CODE = env_code if env_code else secrets.token_hex(8).upper()
    return SETUP_CODE

def seed_demo_data():
    """Popula um banco temporário de demonstração com dados 100% fictícios."""
    conn = get_db()
    c = conn.cursor()
    now_str = datetime.now().isoformat()
    mes_atual = date.today().strftime('%Y-%m')
    ano, mes = map(int, mes_atual.split('-'))
    next_mes = mes + 1 if mes < 12 else 1
    next_ano = ano if mes < 12 else ano + 1
    mes_seguinte = f"{next_ano:04d}-{next_mes:02d}"

    # Credenciais demo (apenas no modo --demo)
    demo_email = 'demo@financas-aberto.local'
    demo_pass = 'DemoAberto2026!'
    pwd_hash, salt = hash_password(demo_pass)
    c.execute("INSERT OR REPLACE INTO config (key, value) VALUES ('admin_password_hash', ?)", (pwd_hash,))
    c.execute("INSERT OR REPLACE INTO config (key, value) VALUES ('admin_salt', ?)", (salt,))
    c.execute("INSERT OR REPLACE INTO config (key, value) VALUES ('admin_email', ?)", (demo_email,))
    c.execute("INSERT OR REPLACE INTO config (key, value) VALUES ('moeda', 'BRL')")
    c.execute("INSERT OR REPLACE INTO config (key, value) VALUES ('meta_reserva', '5000.00')")

    # Meses
    c.execute("INSERT OR IGNORE INTO meses (mes_ref, renda_fixa, limite_gastos, criado_em) VALUES (?, 4500.0, 2800.0, ?)", (mes_atual, now_str))
    c.execute("INSERT OR IGNORE INTO meses (mes_ref, renda_fixa, limite_gastos, criado_em) VALUES (?, 4500.0, 2800.0, ?)", (mes_seguinte, now_str))

    # Formas de pagamento fictícias
    c.execute("INSERT INTO cartoes (nome, tipo, cor, dia_fechamento, dia_vencimento, limite, ativo) VALUES ('Cartão Exemplo Crédito', 'credito', '#6366f1', 25, 5, 3500.0, 1)")
    fp_cred = c.lastrowid
    c.execute("INSERT INTO cartoes (nome, tipo, cor, ativo) VALUES ('Conta Corrente Débito', 'debito', '#10b981', 1)")
    fp_deb = c.lastrowid
    c.execute("INSERT INTO cartoes (nome, tipo, cor, ativo) VALUES ('Pix Banco Digital', 'pix', '#06b6d4', 1)")
    fp_pix = c.lastrowid
    c.execute("INSERT INTO cartoes (nome, tipo, cor, ativo) VALUES ('Dinheiro', 'dinheiro', '#f59e0b', 1)")

    # Buscar categorias
    c.execute("SELECT id, nome FROM categorias")
    cats = {row['nome']: row['id'] for row in c.fetchall()}
    cat_mercado = cats.get('Mercado', 1)
    cat_transp = cats.get('Transporte', 2)
    cat_alim = cats.get('Alimentação', 3)
    cat_lazer = cats.get('Lazer', 5)
    cat_outros = cats.get('Outros', 7)

    # Lançamentos fictícios
    lancs = [
        (mes_atual, f"{mes_atual}-03", cat_mercado, fp_deb, 342.80, 'Supermercado da semana'),
        (mes_atual, f"{mes_atual}-06", cat_transp, fp_pix, 48.50, 'Corrida aplicativo'),
        (mes_atual, f"{mes_atual}-09", cat_alim, fp_deb, 89.90, 'Almoço em família'),
        (mes_atual, f"{mes_atual}-12", cat_lazer, fp_cred, 120.00, 'Cinema e streaming'),
        (mes_atual, f"{mes_atual}-15", cat_mercado, fp_pix, 215.40, 'Feira e hortifrúti'),
    ]
    for mref, dt, cid, fid, val, desc in lancs:
        c.execute("""
        INSERT INTO lancamentos (mes_ref, data_compra, categoria_id, cartao_id, valor, descricao, parcelado, parcela_atual, total_parcelas, criado_em)
        VALUES (?, ?, ?, ?, ?, ?, 0, 1, 1, ?)
        """, (mref, dt, cid, fid, val, desc, now_str))

    # Compra parcelada fictícia em 3x
    create_lancamento_record(c, {
        'mes_ref': mes_atual,
        'data_compra': f"{mes_atual}-10",
        'categoria_id': cat_outros,
        'cartao_id': fp_cred,
        'valor': 600.0,
        'descricao': 'Fones Bluetooth',
        'parcelado': 1,
        'total_parcelas': 3,
        'tipo_valor': 'total',
    })

    # Contas fixas fictícias
    c.execute("INSERT INTO contas_fixas (nome, valor, dia_vencimento, dias_aviso, ativo) VALUES ('Aluguel', 1400.0, 10, '3,0', 1)")
    cf_alug = c.lastrowid
    c.execute("INSERT INTO contas_fixas (nome, valor, dia_vencimento, dias_aviso, ativo) VALUES ('Internet Fibra', 110.0, 15, '3,0', 1)")
    c.execute("INSERT INTO contas_fixas_status (conta_fixa_id, mes_ref, pago, data_pagamento) VALUES (?, ?, 1, ?)", (cf_alug, mes_atual, f"{mes_atual}-10"))

    # Dívida e Reserva fictícias
    c.execute("INSERT INTO dividas (credor, valor_total, valor_pago, descricao, status, criado_em) VALUES ('Empréstimo Exemplo', 2000.0, 800.0, 'Parcelamento mensal', 'aberta', ?)", (now_str,))
    c.execute("INSERT INTO reserva_movimentacoes (mes_ref, data, tipo, valor, descricao) VALUES (?, ?, 'deposito', 1850.0, 'Reserva inicial de emergência')", (mes_atual, f"{mes_atual}-05"))

    # Compras futuras fictícias
    c.execute("""
    INSERT INTO compras_futuras (nome, valor_estimado, link, mes_previsto, prioridade, observacao, comprado, criado_em)
    VALUES ('Cadeira Ergonômica', 950.0, 'https://exemplo.com/cadeira', ?, 'alta', 'Para home office', 0, ?)
    """, (mes_seguinte, now_str))
    c.execute("""
    INSERT INTO compras_futuras (nome, valor_estimado, link, mes_previsto, prioridade, observacao, comprado, criado_em)
    VALUES ('Mochila Notebook', 220.0, '', ?, 'media', 'Impermeável', 0, ?)
    """, (mes_seguinte, now_str))
    c.execute("""
    INSERT INTO compras_futuras (nome, valor_estimado, link, mes_previsto, prioridade, observacao, comprado, valor_final, data_compra, criado_em, comprado_em)
    VALUES ('Mouse Sem Fio', 150.0, 'https://exemplo.com/mouse', ?, 'baixa', 'Comprado em promoção', 1, 129.90, ?, ?, ?)
    """, (mes_atual, f"{mes_atual}-04", now_str, now_str))

    conn.commit()
    conn.close()


    return demo_email, demo_pass

def check_admin_email_env_mismatch():
    """Avisa no terminal se ADMIN_EMAIL do ambiente difere do admin_email salvo no banco."""
    if is_demo_mode():
        return
    env_admin = (os.environ.get('ADMIN_EMAIL') or '').strip()
    if not env_admin:
        return
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT value FROM config WHERE key = 'admin_email'")
    row = c.fetchone()
    conn.close()
    db_admin = (row['value'] or '').strip() if row else ''
    if db_admin and db_admin.lower() != env_admin.lower():
        print(
            f"[Aviso] ADMIN_EMAIL do ambiente ({env_admin}) difere do admin_email salvo no banco ({db_admin}). "
            "O login usará o e-mail do ambiente."
        )


def main():
    global DB_PATH, APP_SECRET
    is_demo = is_demo_mode()

    print("=" * 60)
    if is_demo:
        os.environ['DEMO_MODE'] = '1'
        APP_SECRET = ''
        for _var in DEMO_IGNORED_ENV_VARS:
            os.environ.pop(_var, None)
        demo_db = os.path.join(tempfile.gettempdir(), f"financas_demo_{os.getpid()}.db")
        if os.path.exists(demo_db):
            os.remove(demo_db)
        DB_PATH = demo_db
        print("Inicializando Finanças Pessoais Abertas [MODO DEMO]...")
        init_db()
        seed_initial_data()
        demo_email, demo_pass = seed_demo_data()
        print("Banco temporário de demonstração criado com dados fictícios.")
        print(f"  E-mail demo: {demo_email}")
        print(f"  Senha demo:  {demo_pass}")
    else:
        print("Inicializando Finanças Pessoais Abertas...")
        init_db()
        seed_initial_data()
        perform_daily_backup()
        check_admin_email_env_mismatch()
        if not is_setup_complete():
            code = ensure_setup_code()
            print("-" * 60)
            print("PRIMEIRO ACESSO - CÓDIGO DE CONFIGURAÇÃO INICIAL:")
            print(f"  {code}")
            print("Informe este código na tela de configuração do administrador.")
            print("(Válido apenas até concluir o setup inicial.)")
            print("-" * 60)

    # Start reminder and backup background thread
    if not is_demo:
        t = threading.Thread(target=background_reminder_worker, daemon=True)
        t.start()

    local_ip = get_local_ip()
    server_address = (HOST, PORT)
    httpd = ThreadedHTTPServer(server_address, AppRequestHandler)
    print(f"Servidor Finanças Pessoais Abertas rodando em http://{HOST}:{PORT}")
    if HOST == '0.0.0.0':
        print(f"Acesso via rede local: http://{local_ip}:{PORT}")
    else:
        print("Escutando apenas localmente (defina HOST=0.0.0.0 para acessar pela rede).")
    if not is_demo:
        print(f"Backups automáticos salvos em: {BACKUP_DIR} (mantendo os últimos 14)")
    print("=" * 60)

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor encerrado.")
        httpd.server_close()

def start_embedded_server(db_path=None, backup_dir=None, static_dir=None, port=0, app_secret='', setup_code=None):
    """Inicia o servidor em modo embarcado (ex.: Android/Chaquopy), sempre em 127.0.0.1."""
    global DB_PATH, BACKUP_DIR, STATIC_DIR, HOST, PORT, APP_SECRET, SETUP_CODE
    if db_path:
        DB_PATH = db_path
    if backup_dir:
        BACKUP_DIR = backup_dir
        os.makedirs(BACKUP_DIR, exist_ok=True)
    if static_dir:
        STATIC_DIR = static_dir
    HOST = '127.0.0.1'
    PORT = int(port)
    APP_SECRET = app_secret or ''
    if setup_code:
        SETUP_CODE = str(setup_code).strip().upper()

    init_db()
    seed_initial_data()
    perform_daily_backup()
    if not is_setup_complete():
        ensure_setup_code()

    t = threading.Thread(target=background_reminder_worker, daemon=True)
    t.start()

    httpd = ThreadedHTTPServer(('127.0.0.1', PORT), AppRequestHandler)
    actual_port = httpd.server_address[1]
    PORT = actual_port
    httpd.serve_forever()

if __name__ == '__main__':
    main()
