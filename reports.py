"""
Finanças Pessoais Abertas - Módulo de Relatórios e Exportação
Geração de Fatura em PDF, Relatório Mensal em PDF e Planilha XLSX.
Estilização profissional, formatação monetária configurável, totais com fórmulas e rodapés 'Página X de Y'.
"""

import io
import re
from datetime import datetime, date
from collections import defaultdict

from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether, HRFlowable
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle

import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter


class NumberedCanvas(canvas.Canvas):
    """Canvas de dois passos para calcular o total de páginas e adicionar rodapé 'Página X de Y'."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_page_decorations(num_pages)
            super().showPage()
        super().save()

    def draw_page_decorations(self, page_count):
        self.saveState()
        self.setFont('Helvetica', 8)
        self.setFillColor(colors.HexColor('#64748b'))
        # Rodapé
        self.drawString(36, 22, "Finanças Pessoais Abertas — Controle Financeiro Pessoal")
        self.drawRightString(A4[0] - 36, 22, f"Página {self._pageNumber} de {page_count}")
        # Linha fina no rodapé
        self.setStrokeColor(colors.HexColor('#e2e8f0'))
        self.setLineWidth(0.5)
        self.line(36, 32, A4[0] - 36, 32)
        self.restoreState()


CURRENCY_SYMBOLS = {'BRL': 'R$', 'USD': '$', 'EUR': '€'}


def get_currency_symbol(conn):
    """Retorna o símbolo da moeda configurada no banco (BRL -> R$, USD -> $, EUR -> €)."""
    try:
        c = conn.cursor()
        c.execute("SELECT value FROM config WHERE key = 'moeda'")
        row = c.fetchone()
        code = (row['value'] if row else 'BRL').strip().upper()
        return CURRENCY_SYMBOLS.get(code, 'R$')
    except Exception:
        return 'R$'


def format_money_br(val, symbol='R$'):
    """Formata valor monetário usando o símbolo configurado (ex: R$ 1.234,56)."""
    return f"{symbol} {val:,.2f}".replace(',', 'X').replace('.', ',').replace('X', '.')


def format_date_br(dt_str):
    """Converte 'YYYY-MM-DD' para 'DD/MM/AAAA' ou retorna 'sem data'."""
    if not dt_str:
        return "sem data"
    parts = dt_str.split('-')
    if len(parts) == 3:
        return f"{parts[2]}/{parts[1]}/{parts[0]}"
    return dt_str


def parse_installment_info(row):
    """Retorna texto de parcela formatado, ex: '2ª de 2' ou '-'."""
    parcelado = row['parcelado'] if 'parcelado' in row.keys() else 0
    p_atual = row['parcela_atual'] if 'parcela_atual' in row.keys() else 1
    p_total = row['total_parcelas'] if 'total_parcelas' in row.keys() else 1
    desc = (row['descricao'] or '').strip()

    if parcelado and p_total > 1:
        return f"{p_atual}ª de {p_total}"

    # Tenta detectar padrão na descrição (ex: 'iFood (2ª de 2)' ou '2/3')
    m = re.search(r'\((\d+)[ªa]?\s*(?:de|\/)\s*(\d+)\)', desc, re.IGNORECASE)
    if m:
        return f"{m.group(1)}ª de {m.group(2)}"

    m2 = re.search(r'(\d+)\/(\d+)', desc)
    if m2:
        return f"{m2.group(1)}ª de {m2.group(2)}"

    return "-"


def get_card_expenses(conn, card_id, mes_ref=None, data_ini=None, data_fim=None):
    """
    Recupera lançamentos de um cartão ordenados por:
    1. Lançamentos com data em ordem cronológica (data ASC, id ASC)
    2. Lançamentos sem data vão no fim (marcados 'sem data')
    """
    c = conn.cursor()
    params = [card_id]
    where_clauses = ["l.cartao_id = ?"]

    if data_ini and data_fim:
        where_clauses.append("l.data_compra >= ? AND l.data_compra <= ?")
        params.extend([data_ini, data_fim])
    elif mes_ref:
        where_clauses.append("l.mes_ref = ?")
        params.append(mes_ref)

    where_sql = " AND ".join(where_clauses)
    query = f"""
    SELECT l.id, l.mes_ref, l.data_compra, l.valor, COALESCE(l.descricao, '') as descricao,
           l.parcelado, l.parcela_atual, l.total_parcelas,
           c.nome as categoria_nome, c.cor as categoria_cor,
           crt.nome as cartao_nome, crt.tipo as cartao_tipo, crt.dia_fechamento
    FROM lancamentos l
    JOIN categorias c ON l.categoria_id = c.id
    JOIN cartoes crt ON l.cartao_id = crt.id
    WHERE {where_sql}
    ORDER BY 
        CASE WHEN l.data_compra IS NULL OR l.data_compra = '' THEN 1 ELSE 0 END ASC,
        l.data_compra ASC,
        l.id ASC
    """
    c.execute(query, params)
    return [dict(r) for r in c.fetchall()]


def generate_fatura_pdf(conn, card_id, mes_ref=None, data_ini=None, data_fim=None, custom_period_label=None):
    """
    Gera PDF da fatura do cartão A4 profissional pronto para envio via WhatsApp.
    Retorna (pdf_bytes, total_fatura).
    """
    expenses = get_card_expenses(conn, card_id, mes_ref, data_ini, data_fim)
    symbol = get_currency_symbol(conn)
    fmt = lambda v: format_money_br(v, symbol)

    # Buscar nome do cartão e dia de fechamento
    c = conn.cursor()
    c.execute("SELECT id, nome, tipo, dia_fechamento FROM cartoes WHERE id = ?", (card_id,))
    card_row = c.fetchone()
    card_nome = card_row['nome'] if card_row else f"Cartão {card_id}"

    # Período legível
    if custom_period_label:
        periodo_str = custom_period_label
    elif data_ini and data_fim:
        periodo_str = f"{format_date_br(data_ini)} a {format_date_br(data_fim)}"
    elif mes_ref:
        parts = mes_ref.split('-')
        meses_pt = {'01':'Janeiro','02':'Fevereiro','03':'Março','04':'Abril','05':'Maio','06':'Junho',
                    '07':'Julho','08':'Agosto','09':'Setembro','10':'Outubro','11':'Novembro','12':'Dezembro'}
        mes_nome = meses_pt.get(parts[1], parts[1]) if len(parts) == 2 else mes_ref
        periodo_str = f"{mes_nome}/{parts[0]} (ref: {mes_ref})"
    else:
        periodo_str = "Todos os lançamentos"

    data_geracao = datetime.now().strftime("%d/%m/%Y às %H:%M")

    # Cálculos
    total_fatura = round(sum(r['valor'] for r in expenses), 2)

    por_categoria = defaultdict(lambda: {'total': 0.0, 'qtd': 0})
    for r in expenses:
        cat = r['categoria_nome']
        por_categoria[cat]['total'] += r['valor']
        por_categoria[cat]['qtd'] += 1

    cats_sorted = sorted(por_categoria.items(), key=lambda x: x[1]['total'], reverse=True)

    # Construção do PDF
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=36,
        rightMargin=36,
        topMargin=36,
        bottomMargin=42
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        'DocTitle',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=18,
        leading=22,
        textColor=colors.HexColor('#0f172a')
    )
    sub_style = ParagraphStyle(
        'DocSub',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=9,
        leading=13,
        textColor=colors.HexColor('#475569')
    )
    th_style = ParagraphStyle(
        'TH',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=8,
        leading=10,
        textColor=colors.white
    )
    td_style = ParagraphStyle(
        'TD',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8,
        leading=11,
        textColor=colors.HexColor('#1e293b')
    )
    td_muted_style = ParagraphStyle(
        'TDMuted',
        parent=styles['Normal'],
        fontName='Helvetica-Oblique',
        fontSize=8,
        leading=11,
        textColor=colors.HexColor('#94a3b8')
    )
    td_right_style = ParagraphStyle(
        'TDRight',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=8,
        leading=11,
        alignment=2,
        textColor=colors.HexColor('#0f172a')
    )
    h2_style = ParagraphStyle(
        'H2',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=11,
        leading=15,
        textColor=colors.HexColor('#1e293b')
    )

    story = []

    # Cabeçalho
    story.append(Paragraph(f"Fatura do cartão {card_nome}", title_style))
    story.append(Spacer(1, 4))
    story.append(Paragraph(f"<b>Período:</b> {periodo_str} &nbsp;|&nbsp; <b>Gerado em:</b> {data_geracao}", sub_style))
    story.append(Spacer(1, 12))

    # Card Destaque Grande: TOTAL A PAGAR
    destaque_data = [
        [
            Paragraph("<font size=9 color='#64748b'><b>TOTAL A PAGAR DESTA FATURA</b></font>", styles['Normal']),
            Paragraph(f"<font size=10 color='#64748b'><b>{len(expenses)}</b> lançamentos</font>", ParagraphStyle('R', parent=styles['Normal'], alignment=2))
        ],
        [
            Paragraph(f"<font size=20 color='#0f172a'><b>{fmt(total_fatura)}</b></font>", styles['Normal']),
            Paragraph(f"<font size=8 color='#059669'>✓ Pronto para conferência</font>", ParagraphStyle('R2', parent=styles['Normal'], alignment=2))
        ]
    ]
    destaque_table = Table(destaque_data, colWidths=[340, 183])
    destaque_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#f8fafc')),
        ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#cbd5e1')),
        ('PADDING', (0, 0), (-1, -1), 8),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 2),
        ('TOPPADDING', (0, 1), (-1, 1), 2),
    ]))
    story.append(destaque_table)
    story.append(Spacer(1, 14))

    # Tabela de Lançamentos
    story.append(Paragraph("Detalhamento dos Lançamentos", h2_style))
    story.append(Spacer(1, 6))

    table_data = [[
        Paragraph("Data", th_style),
        Paragraph("Categoria", th_style),
        Paragraph("Descrição", th_style),
        Paragraph("Parcela", th_style),
        Paragraph("Valor", ParagraphStyle('THR', parent=th_style, alignment=2))
    ]]

    if not expenses:
        table_data.append([
            Paragraph("Nenhum lançamento no período.", td_muted_style),
            Paragraph("-", td_style),
            Paragraph("-", td_style),
            Paragraph("-", td_style),
            Paragraph(fmt(0.0), td_right_style)
        ])
    else:
        for r in expenses:
            dt_txt = format_date_br(r['data_compra'])
            dt_p = Paragraph(dt_txt, td_muted_style if dt_txt == "sem data" else td_style)
            cat_p = Paragraph(r['categoria_nome'], td_style)
            desc_txt = r['descricao'] or '-'
            desc_p = Paragraph(desc_txt, td_style)
            parc_p = Paragraph(parse_installment_info(r), td_style)
            val_p = Paragraph(fmt(r['valor']), td_right_style)
            table_data.append([dt_p, cat_p, desc_p, parc_p, val_p])

    # Linha Total da Tabela (deve bater rigorosamente com o destaque)
    table_data.append([
        Paragraph("<b>TOTAL GERAL</b>", ParagraphStyle('TG', parent=td_style, fontName='Helvetica-Bold')),
        Paragraph("", td_style),
        Paragraph("", td_style),
        Paragraph(f"<b>{len(expenses)} itens</b>", ParagraphStyle('TGI', parent=td_style, fontName='Helvetica-Bold')),
        Paragraph(f"<b>{fmt(total_fatura)}</b>", ParagraphStyle('TGV', parent=td_right_style, fontName='Helvetica-Bold', fontSize=9))
    ])

    # Largura total disponível: 595.27 - 72 = 523.27
    col_widths = [65, 85, 233, 60, 80]
    t = Table(table_data, colWidths=col_widths, repeatRows=1)
    
    t_style = [
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1e293b')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('PADDING', (0, 0), (-1, -1), 4),
        ('GRID', (0, 0), (-1, -2), 0.5, colors.HexColor('#e2e8f0')),
        ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#e2e8f0')),
        ('LINEABOVE', (0, -1), (-1, -1), 1, colors.HexColor('#94a3b8')),
    ]
    # Linhas alternadas
    for i in range(1, len(table_data) - 1):
        if i % 2 == 0:
            t_style.append(('BACKGROUND', (0, i), (-1, i), colors.HexColor('#f8fafc')))
    t.setStyle(TableStyle(t_style))
    story.append(t)
    story.append(Spacer(1, 14))

    # Resumo por Categoria
    resumo_story = []
    resumo_story.append(Paragraph("Resumo por Categoria", h2_style))
    resumo_story.append(Spacer(1, 6))

    cat_table_data = [[
        Paragraph("Categoria", th_style),
        Paragraph("Qtd", ParagraphStyle('THC', parent=th_style, alignment=1)),
        Paragraph("Percentual", ParagraphStyle('THC2', parent=th_style, alignment=1)),
        Paragraph("Total", ParagraphStyle('THRC', parent=th_style, alignment=2))
    ]]
    for cat_nome, info in cats_sorted:
        pct = (info['total'] / total_fatura * 100) if total_fatura > 0 else 0.0
        cat_table_data.append([
            Paragraph(cat_nome, td_style),
            Paragraph(str(info['qtd']), ParagraphStyle('TC', parent=td_style, alignment=1)),
            Paragraph(f"{pct:.1f}%", ParagraphStyle('TC2', parent=td_style, alignment=1)),
            Paragraph(fmt(info['total']), td_right_style)
        ])
    cat_table_data.append([
        Paragraph("<b>Total das Categorias</b>", ParagraphStyle('CTG', parent=td_style, fontName='Helvetica-Bold')),
        Paragraph(f"<b>{len(expenses)}</b>", ParagraphStyle('CTGC', parent=td_style, fontName='Helvetica-Bold', alignment=1)),
        Paragraph("<b>100.0%</b>", ParagraphStyle('CTGP', parent=td_style, fontName='Helvetica-Bold', alignment=1)),
        Paragraph(f"<b>{fmt(total_fatura)}</b>", ParagraphStyle('CTGV', parent=td_right_style, fontName='Helvetica-Bold'))
    ])

    cat_t = Table(cat_table_data, colWidths=[200, 60, 80, 183])
    cat_style = [
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#334155')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('PADDING', (0, 0), (-1, -1), 4),
        ('GRID', (0, 0), (-1, -2), 0.5, colors.HexColor('#e2e8f0')),
        ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#e2e8f0')),
        ('LINEABOVE', (0, -1), (-1, -1), 1, colors.HexColor('#94a3b8')),
    ]
    for i in range(1, len(cat_table_data) - 1):
        if i % 2 == 0:
            cat_style.append(('BACKGROUND', (0, i), (-1, i), colors.HexColor('#f8fafc')))
    cat_t.setStyle(TableStyle(cat_style))
    resumo_story.append(cat_t)

    story.append(KeepTogether(resumo_story))

    # Construção do documento
    doc.build(story, canvasmaker=NumberedCanvas)
    return buf.getvalue(), total_fatura


def get_month_expenses_all(conn, mes_ref):
    """Retorna todos os lançamentos de um mês de referência ordenados."""
    c = conn.cursor()
    query = """
    SELECT l.id, l.mes_ref, l.data_compra, l.valor, COALESCE(l.descricao, '') as descricao,
           l.parcelado, l.parcela_atual, l.total_parcelas,
           c.nome as categoria_nome, c.cor as categoria_cor,
           crt.nome as cartao_nome, crt.tipo as cartao_tipo
    FROM lancamentos l
    JOIN categorias c ON l.categoria_id = c.id
    JOIN cartoes crt ON l.cartao_id = crt.id
    WHERE l.mes_ref = ?
    ORDER BY 
        CASE WHEN l.data_compra IS NULL OR l.data_compra = '' THEN 1 ELSE 0 END ASC,
        l.data_compra ASC,
        l.id ASC
    """
    c.execute(query, (mes_ref,))
    return [dict(r) for r in c.fetchall()]


def generate_mes_pdf(conn, mes_ref):
    """
    Gera PDF do Mês Inteiro (todos os cartões) com resumo, detalhamento por categoria e por cartão.
    Retorna (pdf_bytes, total_mes).
    """
    expenses = get_month_expenses_all(conn, mes_ref)
    total_mes = round(sum(r['valor'] for r in expenses), 2)
    symbol = get_currency_symbol(conn)
    fmt = lambda v: format_money_br(v, symbol)

    parts = mes_ref.split('-')
    meses_pt = {'01':'Janeiro','02':'Fevereiro','03':'Março','04':'Abril','05':'Maio','06':'Junho',
                '07':'Julho','08':'Agosto','09':'Setembro','10':'Outubro','11':'Novembro','12':'Dezembro'}
    mes_nome = meses_pt.get(parts[1], parts[1]) if len(parts) == 2 else mes_ref
    periodo_str = f"{mes_nome} de {parts[0]} ({mes_ref})"
    data_geracao = datetime.now().strftime("%d/%m/%Y às %H:%M")

    # Agrupamentos
    por_categoria = defaultdict(lambda: {'total': 0.0, 'qtd': 0})
    por_cartao = defaultdict(lambda: {'total': 0.0, 'qtd': 0})
    for r in expenses:
        por_categoria[r['categoria_nome']]['total'] += r['valor']
        por_categoria[r['categoria_nome']]['qtd'] += 1
        por_cartao[r['cartao_nome']]['total'] += r['valor']
        por_cartao[r['cartao_nome']]['qtd'] += 1

    cats_sorted = sorted(por_categoria.items(), key=lambda x: x[1]['total'], reverse=True)
    cards_sorted = sorted(por_cartao.items(), key=lambda x: x[1]['total'], reverse=True)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=36,
        rightMargin=36,
        topMargin=36,
        bottomMargin=42
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        'DocTitle',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=18,
        leading=22,
        textColor=colors.HexColor('#0f172a')
    )
    sub_style = ParagraphStyle(
        'DocSub',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=9,
        leading=13,
        textColor=colors.HexColor('#475569')
    )
    th_style = ParagraphStyle(
        'TH',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=8,
        leading=10,
        textColor=colors.white
    )
    td_style = ParagraphStyle(
        'TD',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8,
        leading=11,
        textColor=colors.HexColor('#1e293b')
    )
    td_muted_style = ParagraphStyle(
        'TDMuted',
        parent=styles['Normal'],
        fontName='Helvetica-Oblique',
        fontSize=8,
        leading=11,
        textColor=colors.HexColor('#94a3b8')
    )
    td_right_style = ParagraphStyle(
        'TDRight',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=8,
        leading=11,
        alignment=2,
        textColor=colors.HexColor('#0f172a')
    )
    h2_style = ParagraphStyle(
        'H2',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=11,
        leading=15,
        textColor=colors.HexColor('#1e293b')
    )

    story = []

    # Cabeçalho
    story.append(Paragraph(f"Relatório Mensal Consolidado — {periodo_str}", title_style))
    story.append(Spacer(1, 4))
    story.append(Paragraph(f"<b>Mês de Referência:</b> {mes_ref} &nbsp;|&nbsp; <b>Gerado em:</b> {data_geracao}", sub_style))
    story.append(Spacer(1, 12))

    # Destaque
    destaque_data = [
        [
            Paragraph("<font size=9 color='#64748b'><b>TOTAL CONSOLIDADO DO MÊS</b></font>", styles['Normal']),
            Paragraph(f"<font size=10 color='#64748b'><b>{len(expenses)}</b> lançamentos no mês</font>", ParagraphStyle('R', parent=styles['Normal'], alignment=2))
        ],
        [
            Paragraph(f"<font size=20 color='#0f172a'><b>{fmt(total_mes)}</b></font>", styles['Normal']),
            Paragraph(f"<font size=8 color='#059669'>Todos os cartões e despesas</font>", ParagraphStyle('R2', parent=styles['Normal'], alignment=2))
        ]
    ]
    destaque_table = Table(destaque_data, colWidths=[340, 183])
    destaque_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#f8fafc')),
        ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#cbd5e1')),
        ('PADDING', (0, 0), (-1, -1), 8),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    story.append(destaque_table)
    story.append(Spacer(1, 14))

    # Resumos lado a lado: Por Categoria e Por Cartão
    story.append(Paragraph("Resumo por Categoria e Cartão", h2_style))
    story.append(Spacer(1, 6))

    # Tabela por categoria
    cat_rows = [[
        Paragraph("Categoria", th_style),
        Paragraph("Qtd", ParagraphStyle('TC', parent=th_style, alignment=1)),
        Paragraph("Total", ParagraphStyle('TR', parent=th_style, alignment=2))
    ]]
    for c_nome, c_info in cats_sorted:
        cat_rows.append([
            Paragraph(c_nome, td_style),
            Paragraph(str(c_info['qtd']), ParagraphStyle('TC', parent=td_style, alignment=1)),
            Paragraph(fmt(c_info['total']), td_right_style)
        ])
    t_cat = Table(cat_rows, colWidths=[140, 35, 75])
    t_cat_style = [
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#334155')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('PADDING', (0, 0), (-1, -1), 3),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e2e8f0')),
    ]
    t_cat.setStyle(TableStyle(t_cat_style))

    # Tabela por cartão
    card_rows = [[
        Paragraph("Cartão", th_style),
        Paragraph("Qtd", ParagraphStyle('TC', parent=th_style, alignment=1)),
        Paragraph("Total", ParagraphStyle('TR', parent=th_style, alignment=2))
    ]]
    for crt_nome, crt_info in cards_sorted:
        card_rows.append([
            Paragraph(crt_nome, td_style),
            Paragraph(str(crt_info['qtd']), ParagraphStyle('TC', parent=td_style, alignment=1)),
            Paragraph(fmt(crt_info['total']), td_right_style)
        ])
    t_card = Table(card_rows, colWidths=[140, 35, 75])
    t_card_style = [
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#334155')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('PADDING', (0, 0), (-1, -1), 3),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e2e8f0')),
    ]
    t_card.setStyle(TableStyle(t_card_style))

    grid_table = Table([[t_cat, t_card]], colWidths=[255, 268])
    grid_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('PADDING', (0, 0), (-1, -1), 0),
    ]))
    story.append(grid_table)
    story.append(Spacer(1, 14))

    # Tabela completa de todos os lançamentos
    story.append(Paragraph("Todos os Lançamentos do Mês", h2_style))
    story.append(Spacer(1, 6))

    table_data = [[
        Paragraph("Data", th_style),
        Paragraph("Categoria", th_style),
        Paragraph("Cartão", th_style),
        Paragraph("Descrição", th_style),
        Paragraph("Parcela", th_style),
        Paragraph("Valor", ParagraphStyle('THR', parent=th_style, alignment=2))
    ]]

    for r in expenses:
        dt_txt = format_date_br(r['data_compra'])
        dt_p = Paragraph(dt_txt, td_muted_style if dt_txt == "sem data" else td_style)
        cat_p = Paragraph(r['categoria_nome'], td_style)
        crt_p = Paragraph(r['cartao_nome'], td_style)
        desc_p = Paragraph(r['descricao'] or '-', td_style)
        parc_p = Paragraph(parse_installment_info(r), td_style)
        val_p = Paragraph(fmt(r['valor']), td_right_style)
        table_data.append([dt_p, cat_p, crt_p, desc_p, parc_p, val_p])

    table_data.append([
        Paragraph("<b>TOTAL GERAL</b>", ParagraphStyle('TG', parent=td_style, fontName='Helvetica-Bold')),
        Paragraph("", td_style),
        Paragraph("", td_style),
        Paragraph("", td_style),
        Paragraph(f"<b>{len(expenses)} itens</b>", ParagraphStyle('TGI', parent=td_style, fontName='Helvetica-Bold')),
        Paragraph(f"<b>{fmt(total_mes)}</b>", ParagraphStyle('TGV', parent=td_right_style, fontName='Helvetica-Bold', fontSize=9))
    ])

    col_widths = [60, 75, 80, 175, 55, 78]
    t = Table(table_data, colWidths=col_widths, repeatRows=1)
    t_style = [
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1e293b')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('PADDING', (0, 0), (-1, -1), 4),
        ('GRID', (0, 0), (-1, -2), 0.5, colors.HexColor('#e2e8f0')),
        ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#e2e8f0')),
        ('LINEABOVE', (0, -1), (-1, -1), 1, colors.HexColor('#94a3b8')),
    ]
    for i in range(1, len(table_data) - 1):
        if i % 2 == 0:
            t_style.append(('BACKGROUND', (0, i), (-1, i), colors.HexColor('#f8fafc')))
    t.setStyle(TableStyle(t_style))
    story.append(t)

    doc.build(story, canvasmaker=NumberedCanvas)
    return buf.getvalue(), total_mes


def generate_mes_xlsx(conn, mes_ref):
    """
    Gera arquivo XLSX do mês inteiro com:
    - 4 Abas: 'Resumo', 'Lançamentos', 'Por Categoria', 'Por Cartão'
    - Valores numéricos reais em R$ (formato 'R$ #,##0.00')
    - Linhas de totais usando fórmula Excel '=SUM(...)'
    - Estilização limpa e profissional com larguras de coluna ajustadas
    Retorna (xlsx_bytes, total_mes).
    """
    expenses = get_month_expenses_all(conn, mes_ref)
    total_mes = round(sum(r['valor'] for r in expenses), 2)
    symbol = get_currency_symbol(conn)
    fmt = lambda v: format_money_br(v, symbol)

    # Buscar dados de renda fixa e limite do mês
    c = conn.cursor()
    c.execute("SELECT renda_fixa, limite_gastos FROM meses WHERE mes_ref = ?", (mes_ref,))
    m_row = c.fetchone()
    renda_fixa = float(m_row['renda_fixa']) if m_row else 0.00
    limite_gastos = float(m_row['limite_gastos']) if m_row else 0.00

    wb = openpyxl.Workbook()
    # Estilos padrão
    font_header = Font(name='Calibri', size=11, bold=True, color='FFFFFF')
    fill_header = PatternFill(start_color='1E293B', end_color='1E293B', fill_type='solid')
    font_bold = Font(name='Calibri', size=11, bold=True)
    border_thin = Border(
        left=Side(style='thin', color='E2E8F0'),
        right=Side(style='thin', color='E2E8F0'),
        top=Side(style='thin', color='E2E8F0'),
        bottom=Side(style='thin', color='E2E8F0')
    )
    fill_total = PatternFill(start_color='E2E8F0', end_color='E2E8F0', fill_type='solid')
    symbol = get_currency_symbol(conn)
    money_format = f'"{symbol}" #,##0.00'

    # ─────────────────────────────────────────────────────────────
    # ABA 1: RESUMO
    # ─────────────────────────────────────────────────────────────
    ws_resumo = wb.active
    ws_resumo.title = "Resumo"
    ws_resumo.views.sheetView[0].showGridLines = True

    ws_resumo['A1'] = "FINANÇAS PESSOAIS ABERTAS — RESUMO DO MÊS"
    ws_resumo['A1'].font = Font(name='Calibri', size=14, bold=True, color='0F172A')
    ws_resumo['A2'] = f"Mês de Referência: {mes_ref}  |  Gerado em: {datetime.now().strftime('%d/%m/%Y %H:%M')}"
    ws_resumo['A2'].font = Font(name='Calibri', size=10, italic=True, color='64748B')

    ws_resumo['A4'] = "Indicador"
    ws_resumo['B4'] = "Valor (R$)"
    ws_resumo['A4'].font = font_header
    ws_resumo['B4'].font = font_header
    ws_resumo['A4'].fill = fill_header
    ws_resumo['B4'].fill = fill_header

    ws_resumo['A5'] = "Renda Fixa"
    ws_resumo['B5'] = renda_fixa
    ws_resumo['B5'].number_format = money_format

    ws_resumo['A6'] = "Limite de Gastos"
    ws_resumo['B6'] = limite_gastos
    ws_resumo['B6'].number_format = money_format

    ws_resumo['A7'] = "Total de Gastos (Fatura/Lançamentos)"
    # Fórmula referenciando a aba de Lançamentos
    ws_resumo['B7'] = f"=Lançamentos!F{len(expenses)+2}" if expenses else 0.0
    ws_resumo['B7'].number_format = money_format
    ws_resumo['A7'].font = font_bold
    ws_resumo['B7'].font = font_bold

    ws_resumo['A8'] = "Saldo Restante da Renda"
    ws_resumo['B8'] = "=B5-B7"
    ws_resumo['B8'].number_format = money_format
    ws_resumo['A8'].font = font_bold
    ws_resumo['B8'].font = font_bold

    for r in range(4, 9):
        ws_resumo[f'A{r}'].border = border_thin
        ws_resumo[f'B{r}'].border = border_thin

    # ─────────────────────────────────────────────────────────────
    # ABA 2: LANÇAMENTOS
    # ─────────────────────────────────────────────────────────────
    ws_lanc = wb.create_sheet(title="Lançamentos")
    ws_lanc.views.sheetView[0].showGridLines = True

    headers = ["Data da Compra", "Categoria", "Cartão", "Descrição", "Parcela", "Valor (R$)"]
    for col_idx, h in enumerate(headers, 1):
        cell = ws_lanc.cell(row=1, column=col_idx, value=h)
        cell.font = font_header
        cell.fill = fill_header
        cell.alignment = Alignment(horizontal='center' if col_idx in [1, 5] else ('right' if col_idx == 6 else 'left'))

    row_num = 2
    for exp in expenses:
        ws_lanc.cell(row=row_num, column=1, value=format_date_br(exp['data_compra']))
        ws_lanc.cell(row=row_num, column=2, value=exp['categoria_nome'])
        ws_lanc.cell(row=row_num, column=3, value=exp['cartao_nome'])
        ws_lanc.cell(row=row_num, column=4, value=exp['descricao'] or '')
        ws_lanc.cell(row=row_num, column=5, value=parse_installment_info(exp))
        v_cell = ws_lanc.cell(row=row_num, column=6, value=float(exp['valor']))
        v_cell.number_format = money_format

        for col_idx in range(1, 7):
            ws_lanc.cell(row=row_num, column=col_idx).border = border_thin
        row_num += 1

    # Linha de Total com fórmula =SUM(...)
    total_row = row_num
    ws_lanc.cell(row=total_row, column=1, value="TOTAL")
    ws_lanc.cell(row=total_row, column=1).font = font_bold
    for c_i in range(2, 6):
        ws_lanc.cell(row=total_row, column=c_i, value="")
    tot_cell = ws_lanc.cell(row=total_row, column=6)
    if expenses:
        tot_cell.value = f"=SUM(F2:F{total_row-1})"
    else:
        tot_cell.value = 0.0
    tot_cell.font = font_bold
    tot_cell.number_format = money_format
    for c_i in range(1, 7):
        ws_lanc.cell(row=total_row, column=c_i).fill = fill_total
        ws_lanc.cell(row=total_row, column=c_i).border = border_thin

    # ─────────────────────────────────────────────────────────────
    # ABA 3: POR CATEGORIA
    # ─────────────────────────────────────────────────────────────
    ws_cat = wb.create_sheet(title="Por Categoria")
    ws_cat.views.sheetView[0].showGridLines = True

    cat_headers = ["Categoria", "Qtd Lançamentos", "Total (R$)"]
    for col_idx, h in enumerate(cat_headers, 1):
        cell = ws_cat.cell(row=1, column=col_idx, value=h)
        cell.font = font_header
        cell.fill = fill_header

    por_categoria = defaultdict(lambda: {'total': 0.0, 'qtd': 0})
    for r in expenses:
        por_categoria[r['categoria_nome']]['total'] += r['valor']
        por_categoria[r['categoria_nome']]['qtd'] += 1
    cats_sorted = sorted(por_categoria.items(), key=lambda x: x[1]['total'], reverse=True)

    row_num = 2
    for c_nome, c_info in cats_sorted:
        ws_cat.cell(row=row_num, column=1, value=c_nome)
        ws_cat.cell(row=row_num, column=2, value=c_info['qtd'])
        v_cell = ws_cat.cell(row=row_num, column=3, value=round(c_info['total'], 2))
        v_cell.number_format = money_format
        for c_i in range(1, 4):
            ws_cat.cell(row=row_num, column=c_i).border = border_thin
        row_num += 1

    cat_tot_row = row_num
    ws_cat.cell(row=cat_tot_row, column=1, value="TOTAL")
    ws_cat.cell(row=cat_tot_row, column=1).font = font_bold
    qtd_sum = ws_cat.cell(row=cat_tot_row, column=2)
    qtd_sum.value = f"=SUM(B2:B{cat_tot_row-1})" if cats_sorted else 0
    qtd_sum.font = font_bold
    cat_sum = ws_cat.cell(row=cat_tot_row, column=3)
    cat_sum.value = f"=SUM(C2:C{cat_tot_row-1})" if cats_sorted else 0.0
    cat_sum.font = font_bold
    cat_sum.number_format = money_format
    for c_i in range(1, 4):
        ws_cat.cell(row=cat_tot_row, column=c_i).fill = fill_total
        ws_cat.cell(row=cat_tot_row, column=c_i).border = border_thin

    # ─────────────────────────────────────────────────────────────
    # ABA 4: POR CARTÃO
    # ─────────────────────────────────────────────────────────────
    ws_card = wb.create_sheet(title="Por Cartão")
    ws_card.views.sheetView[0].showGridLines = True

    card_headers = ["Cartão", "Qtd Lançamentos", "Total (R$)"]
    for col_idx, h in enumerate(card_headers, 1):
        cell = ws_card.cell(row=1, column=col_idx, value=h)
        cell.font = font_header
        cell.fill = fill_header

    por_cartao = defaultdict(lambda: {'total': 0.0, 'qtd': 0})
    for r in expenses:
        por_cartao[r['cartao_nome']]['total'] += r['valor']
        por_cartao[r['cartao_nome']]['qtd'] += 1
    cards_sorted = sorted(por_cartao.items(), key=lambda x: x[1]['total'], reverse=True)

    row_num = 2
    for crt_nome, crt_info in cards_sorted:
        ws_card.cell(row=row_num, column=1, value=crt_nome)
        ws_card.cell(row=row_num, column=2, value=crt_info['qtd'])
        v_cell = ws_card.cell(row=row_num, column=3, value=round(crt_info['total'], 2))
        v_cell.number_format = money_format
        for c_i in range(1, 4):
            ws_card.cell(row=row_num, column=c_i).border = border_thin
        row_num += 1

    card_tot_row = row_num
    ws_card.cell(row=card_tot_row, column=1, value="TOTAL")
    ws_card.cell(row=card_tot_row, column=1).font = font_bold
    c_qtd_sum = ws_card.cell(row=card_tot_row, column=2)
    c_qtd_sum.value = f"=SUM(B2:B{card_tot_row-1})" if cards_sorted else 0
    c_qtd_sum.font = font_bold
    c_tot_sum = ws_card.cell(row=card_tot_row, column=3)
    c_tot_sum.value = f"=SUM(C2:C{card_tot_row-1})" if cards_sorted else 0.0
    c_tot_sum.font = font_bold
    c_tot_sum.number_format = money_format
    for c_i in range(1, 4):
        ws_card.cell(row=card_tot_row, column=c_i).fill = fill_total
        ws_card.cell(row=card_tot_row, column=c_i).border = border_thin

    # Ajustar largura de colunas automaticamente em todas as abas
    for sheet in wb.worksheets:
        for col in sheet.columns:
            max_len = max(len(str(cell.value or '')) for cell in col)
            col_letter = get_column_letter(col[0].column)
            sheet.column_dimensions[col_letter].width = max(max_len + 4, 12)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue(), total_mes


def build_whatsapp_summary(conn, card_id, mes_ref=None, data_ini=None, data_fim=None, custom_period_label=None):
    """
    Gera texto curto e formatado para envio direto via WhatsApp:
    Cartão, período, total a pagar e quebra por categoria.
    """
    expenses = get_card_expenses(conn, card_id, mes_ref, data_ini, data_fim)
    symbol = get_currency_symbol(conn)
    fmt = lambda v: format_money_br(v, symbol)

    c = conn.cursor()
    c.execute("SELECT nome FROM cartoes WHERE id = ?", (card_id,))
    card_row = c.fetchone()
    card_nome = card_row['nome'] if card_row else f"Cartão {card_id}"

    if custom_period_label:
        periodo_str = custom_period_label
    elif data_ini and data_fim:
        periodo_str = f"{format_date_br(data_ini)} a {format_date_br(data_fim)}"
    elif mes_ref:
        parts = mes_ref.split('-')
        meses_pt = {'01':'Janeiro','02':'Fevereiro','03':'Março','04':'Abril','05':'Maio','06':'Junho',
                    '07':'Julho','08':'Agosto','09':'Setembro','10':'Outubro','11':'Novembro','12':'Dezembro'}
        mes_nome = meses_pt.get(parts[1], parts[1]) if len(parts) == 2 else mes_ref
        periodo_str = f"{mes_nome}/{parts[0]}"
    else:
        periodo_str = "Período geral"

    total = round(sum(r['valor'] for r in expenses), 2)

    por_categoria = defaultdict(float)
    for r in expenses:
        por_categoria[r['categoria_nome']] += r['valor']

    cats_sorted = sorted(por_categoria.items(), key=lambda x: x[1], reverse=True)

    symbol = get_currency_symbol(conn)
    fmt = lambda v: format_money_br(v, symbol)

    lines = [
        f"💳 *Fatura {card_nome}*",
        f"📅 *Período:* {periodo_str}",
        f"💰 *TOTAL A PAGAR:* {fmt(total)}",
        "",
        "📊 *Por Categoria:*"
    ]
    for cat_nome, val in cats_sorted:
        lines.append(f"• {cat_nome}: {fmt(val)}")

    lines.append("")
    lines.append(f"_Fatura gerada em {datetime.now().strftime('%d/%m/%Y às %H:%M')}_")
    return "\n".join(lines)
