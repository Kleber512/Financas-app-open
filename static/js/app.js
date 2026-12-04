/**
 * Finanças Pessoais Abertas - Aplicação Frontend Completa
 */

const App = {
  state: {
    authenticated: false,
    currentMonth: '2026-11',
    monthsList: [],
    monthData: null,
    categories: [],
    cards: [],
    currentTab: 'planilha',
    editingLancamentoId: null,
    recentQuickEntries: [],
    comprasFuturas: { pendentes: [], comprados: [], total_pendente: 0, totais_por_mes: [] }
  },

  formatMoney(val) {
    return (val || 0).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
  },

  formatTipoForma(tipo) {
    const map = {
      credito: 'Crédito',
      debito: 'Débito',
      pix: 'Pix',
      dinheiro: 'Dinheiro',
      vale: 'Vale',
      boleto: 'Boleto',
      outro: 'Outro'
    };
    return map[tipo] || tipo || 'Outro';
  },

  escapeHtml(str) {
    if (str === null || str === undefined) return '';
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  },

  sanitizeUrl(url) {
    if (!url) return '';
    const trimmed = String(url).trim();
    if (!trimmed) return '';
    try {
      const parsed = new URL(trimmed);
      if (parsed.protocol === 'http:' || parsed.protocol === 'https:') {
        return parsed.href;
      }
    } catch (e) {}
    return '';
  },

  showSetupModal() {
    const modal = document.createElement('div');
    modal.id = 'setup-modal';
    modal.className = 'setup-overlay';
    modal.innerHTML = `
      <div class="setup-card">
        <h2 class="setup-title">⚙️ Configuração Inicial</h2>
        <p class="setup-subtitle">Configure seu administrador para começar a usar o OpenKofre.</p>
        <div class="form-group">
          <label class="form-label">Código de Configuração (exibido no terminal ou diálogo) *</label>
          <input id="setup-code" type="text" class="form-control" style="text-transform:uppercase;" placeholder="Ex: A1B2C3D4E5F60718" required>
        </div>
        <div class="form-group">
          <label class="form-label">E-mail *</label>
          <input id="setup-email" type="email" class="form-control" placeholder="seu@email.com" required>
        </div>
        <div class="form-group">
          <label class="form-label">Senha (mínimo 12 caracteres) *</label>
          <input id="setup-password" type="password" class="form-control" placeholder="••••••••••••" required>
        </div>
        <div class="form-group">
          <label class="form-label">Moeda</label>
          <select id="setup-moeda" class="form-control">
            <option value="BRL">BRL — Real Brasileiro (R$)</option>
            <option value="USD">USD — Dólar Americano ($)</option>
            <option value="EUR">EUR — Euro (€)</option>
          </select>
        </div>
        <div class="form-row">
          <div class="form-group">
            <label class="form-label">Renda Mensal (opcional)</label>
            <input id="setup-renda" type="number" step="0.01" min="0" class="form-control" placeholder="0,00">
          </div>
          <div class="form-group">
            <label class="form-label">Limite Mensal (opcional)</label>
            <input id="setup-limite" type="number" step="0.01" min="0" class="form-control" placeholder="0,00">
          </div>
        </div>
        <div id="setup-error" class="setup-error"></div>
        <button onclick="App.submitSetup()" class="btn btn-primary" style="width:100%;padding:12px;font-size:15px;">
          ✅ Concluir Configuração
        </button>
      </div>
    `;
    document.body.appendChild(modal);
  },

  async submitSetup() {
    const setup_code = (document.getElementById('setup-code')?.value || '').trim();
    const email = document.getElementById('setup-email').value.trim();
    const password = document.getElementById('setup-password').value;
    const moeda = document.getElementById('setup-moeda').value;
    const renda = parseFloat(document.getElementById('setup-renda').value) || 0;
    const limite = parseFloat(document.getElementById('setup-limite').value) || 0;
    const errEl = document.getElementById('setup-error');
    errEl.style.display = 'none';

    if (!setup_code) {
      errEl.textContent = 'Informe o código de configuração exibido no terminal.';
      errEl.style.display = 'block';
      return;
    }
    if (!email || !email.includes('@')) {
      errEl.textContent = 'Informe um e-mail válido.';
      errEl.style.display = 'block';
      return;
    }
    if (!password || password.length < 12) {
      errEl.textContent = 'A senha deve ter pelo menos 12 caracteres.';
      errEl.style.display = 'block';
      return;
    }

    try {
      const res = await fetch('/api/setup/init', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ setup_code, email, password, moeda, renda_mensal: renda, limite_mensal: limite })
      });
      const data = await res.json();
      if (res.ok && data.ok) {
        document.getElementById('setup-modal').remove();
        this.showLoginModal(true);
      } else {
        errEl.textContent = data.error || 'Erro ao salvar configuração.';
        errEl.style.display = 'block';
      }
    } catch(e) {
      errEl.textContent = 'Erro de conexão. Tente novamente.';
      errEl.style.display = 'block';
    }
  },

  formatDate(dateStr) {
    if (!dateStr) return '<span style="color: var(--text-secondary); font-style: italic;">Sem data</span>';
    const parts = dateStr.split('-');
    if (parts.length === 3) {
      return `${parts[2]}/${parts[1]}/${parts[0]}`;
    }
    return dateStr;
  },

  formatMonthLabel(mesRef) {
    if (!mesRef) return '';
    const [ano, mes] = mesRef.split('-');
    const mesesNomes = ['', 'Janeiro', 'Fevereiro', 'Março', 'Abril', 'Maio', 'Junho', 'Julho', 'Agosto', 'Setembro', 'Outubro', 'Novembro', 'Dezembro'];
    const idx = parseInt(mes, 10);
    return `${mesesNomes[idx] || mes} de ${ano}`;
  },

  async init() {
    this.bindEvents();

    // No celular, o Lançamento Rápido é a página inicial padrão
    if (window.innerWidth <= 768) {
      this.switchTab('rapido');
    }

    // Verificar se setup inicial foi concluído
    try {
      const setupRes = await fetch('/api/setup/status');
      const setupData = await setupRes.json();
      if (!setupData.setup_complete) {
        this.showSetupModal();
        return;
      }
    } catch(e) {}
    
    // Check auth status
    const token = API.getToken();
    if (!token) {
      this.showLoginModal(true);
      return;
    }

    try {
      await this.loadInitialData();
      await this.checkDueBillAlerts();
      if (window.innerWidth <= 768) {
        this.switchTab('rapido');
      }
    } catch (err) {
      console.error("Erro na inicialização:", err);
      this.showLoginModal(true);
    }
  },

  async loadInitialData() {
    // Load categories and cards
    this.state.categories = await API.getCategorias();
    this.state.cards = await API.getCartoes();
    this.renderQuickEntrySelects();
    
    // Load months (unique, descending)
    const meses = await API.getMeses();
    this.state.monthsList = [...new Set(meses.map(m => m.mes_ref).filter(Boolean))].sort().reverse();
    
    // Default to latest month or current
    if (this.state.monthsList.length > 0) {
      if (!this.state.monthsList.includes(this.state.currentMonth)) {
        this.state.currentMonth = this.state.monthsList[0];
      }
    }

    this.renderMonthChips();
    await this.loadCurrentMonthData();
  },

  async loadCurrentMonthData() {
    try {
      this.state.monthData = await API.getMes(this.state.currentMonth);
      this.render();
    } catch (err) {
      this.showToast('Erro ao carregar dados do mês', 'danger');
    }
  },

  async checkDueBillAlerts() {
    try {
      const res = await API.checkLembretes();
      if (res && res.alertas && res.alertas.length > 0) {
        this.showDueBillModal(res.alertas);
      }
    } catch (e) {
      // ignore
    }
  },

  renderMonthChips() {
    const container = document.getElementById('month-chips');
    if (!container) return;

    const uniqueMonths = [...new Set((this.state.monthsList || []).filter(Boolean))].sort().reverse();
    this.state.monthsList = uniqueMonths;

    container.innerHTML = uniqueMonths.map(m => {
      const active = m === this.state.currentMonth ? 'active' : '';
      const [ano, mes] = m.split('-');
      const label = `${mes}/${ano.slice(2)}`;
      return `<button class="chip-btn ${active}" onclick="App.changeMonth('${this.escapeHtml(m)}')">${this.escapeHtml(label)}</button>`;
    }).join('');
  },

  async changeMonth(mesRef) {
    this.state.currentMonth = mesRef;
    this.renderMonthChips();
    await this.loadCurrentMonthData();
    if (this.state.currentTab === 'estatisticas') {
      this.renderEstatisticas();
    }
  },

  switchTab(tabName) {
    this.state.currentTab = tabName;

    if (this._rapidoFocusTimer) {
      clearTimeout(this._rapidoFocusTimer);
      this._rapidoFocusTimer = null;
    }

    // Evita que um input oculto na aba anterior mantenha foco/teclado preso no WebView
    if (document.activeElement && typeof document.activeElement.blur === 'function') {
      document.activeElement.blur();
    }
    
    // Update bottom nav
    document.querySelectorAll('.bottom-nav .nav-item').forEach(el => {
      el.classList.toggle('active', el.dataset.tab === tabName);
    });

    // Update desktop nav
    document.querySelectorAll('.desktop-nav button').forEach(el => {
      const match = el.getAttribute('onclick') && el.getAttribute('onclick').includes(`'${tabName}'`);
      el.classList.toggle('btn-primary', !!match);
      el.classList.toggle('btn-outline', !match);
    });

    // Toggle views
    document.querySelectorAll('.tab-view').forEach(view => {
      view.style.display = view.id === `view-${tabName}` ? 'block' : 'none';
    });

    // Aba Mercado não exibe os cartões de estatística/resumo do topo
    const isMercado = tabName === 'mercado';
    const summaryGrid = document.getElementById('summary-grid');
    const limitAlert = document.getElementById('limit-alert-box');
    const onboardingGuide = document.getElementById('onboarding-guide');
    const fabBtn = document.querySelector('.fab-btn');
    if (summaryGrid) summaryGrid.style.display = isMercado ? 'none' : '';
    if (fabBtn) fabBtn.style.display = isMercado ? 'none' : '';
    if (isMercado) {
      if (limitAlert) limitAlert.style.display = 'none';
      if (onboardingGuide) onboardingGuide.style.display = 'none';
    } else if (this.state.monthData) {
      this.renderLimitAlert(this.state.monthData);
      this.renderOnboardingGuide(this.state.monthData);
    }

    // Garante que a nova aba fique visível no topo ao trocar de uma aba longa
    window.scrollTo(0, 0);

    if (tabName === 'rapido') {
      this.renderQuickEntrySelects();
      const valInput = document.getElementById('rapido-valor');
      if (valInput) {
        this._rapidoFocusTimer = setTimeout(() => {
          if (this.state.currentTab === 'rapido') {
            valInput.focus();
          }
        }, 150);
      }
    } else if (tabName === 'mercado') {
      if (window.Mercado) Mercado.openTab();
    } else if (tabName === 'estatisticas') {
      this.renderEstatisticas();
    } else if (tabName === 'metas') {
      this.renderMetas();
    } else if (tabName === 'compras') {
      this.renderComprasFuturas();
    } else if (tabName === 'ajustes') {
      this.renderAjustes();
    }
  },

  render() {
    const data = this.state.monthData;
    if (!data) return;

    // 1. Update Month Title
    const titleEl = document.getElementById('current-month-display');
    if (titleEl) {
      titleEl.innerText = this.formatMonthLabel(data.mes_ref);
    }

    // 2. Render Onboarding Guide (hidden once user has payment method & transaction)
    this.renderOnboardingGuide(data);

    // 2b. Render Limit Banner
    this.renderLimitAlert(data);

    // 3. Render Financial Summary Cards
    this.renderSummaryCards(data);

    // 4. Render Spreadsheet Table View
    this.renderSpreadsheet(data);

    // 5. Render Overview tab
    this.renderResumoTab(data);
  },

  renderOnboardingGuide(data) {
    const box = document.getElementById('onboarding-guide');
    if (!box) return;

    const hasCards = (this.state.cards || []).some(c => c.ativo !== 0);
    const hasLancamentos = (data.por_categoria || []).some(g => g.itens && g.itens.length > 0);

    if (hasCards && hasLancamentos) {
      box.style.display = 'none';
      box.innerHTML = '';
      return;
    }

    box.style.display = 'block';
    box.innerHTML = `
      <div class="chart-card" style="border-color: var(--accent);">
        <div class="chart-card-title" style="margin-bottom: 10px;">👋 Primeiros Passos</div>
        <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 10px;">
          <div class="surface-box-muted">
            <div style="font-weight: 700; margin-bottom: 4px;">${hasCards ? '✅' : '1.'} Forma de Pagamento</div>
            <div style="font-size: 12px; color: var(--text-secondary); margin-bottom: 8px;">Adicione seu cartão, débito, Pix ou dinheiro.</div>
            <button class="btn btn-outline btn-sm" onclick="App.switchTab('ajustes')">Ir para Ajustes</button>
          </div>
          <div class="surface-box-muted">
            <div style="font-weight: 700; margin-bottom: 4px;">2. Conferir Categorias</div>
            <div style="font-size: 12px; color: var(--text-secondary); margin-bottom: 8px;">Veja as categorias padrão abaixo ou crie novas.</div>
            <button class="btn btn-outline btn-sm" onclick="App.openNewCategoryModal()">+ Nova Categoria</button>
          </div>
          <div class="surface-box-muted">
            <div style="font-weight: 700; margin-bottom: 4px;">${hasLancamentos ? '✅' : '3.'} Primeiro Lançamento</div>
            <div style="font-size: 12px; color: var(--text-secondary); margin-bottom: 8px;">Registre sua primeira compra ou despesa do mês.</div>
            <button class="btn btn-primary btn-sm" onclick="App.openNewLancamentoModal()">+ Lançamento</button>
          </div>
        </div>
      </div>
    `;
  },

  renderLimitAlert(data) {
    const alertBox = document.getElementById('limit-alert-box');
    if (!alertBox) return;

    const limite = data.limite_gastos || 0.0;
    const total = data.total_gastos || 0.0;
    const percent = data.limite_percent || 0.0;

    if (limite <= 0) {
      alertBox.style.display = 'none';
      alertBox.innerHTML = '';
      return;
    }

    if (total > limite) {
      const estourou = (total - limite).toFixed(2);
      alertBox.innerHTML = `
        <div class="alert-banner danger">
          <span style="font-size: 20px;">🚨</span>
          <div style="flex: 1;">
            <strong>Atenção: Limite Geral de Gastos Estourado!</strong><br>
            Você ultrapassou o teto mensal de ${this.formatMoney(limite)} em <strong>${this.formatMoney(estourou)}</strong> (${percent}% do limite utilizado).
          </div>
        </div>
      `;
      alertBox.style.display = 'block';
    } else if (percent >= 80) {
      const falta = (limite - total).toFixed(2);
      alertBox.innerHTML = `
        <div class="alert-banner warning">
          <span style="font-size: 20px;">⚠️</span>
          <div style="flex: 1;">
            <strong>Alerta: Você atingiu ${percent}% do limite mensal!</strong><br>
            Restam apenas <strong>${this.formatMoney(falta)}</strong> antes de estourar o limite de ${this.formatMoney(limite)}.
          </div>
        </div>
      `;
      alertBox.style.display = 'block';
    } else {
      alertBox.style.display = 'none';
      alertBox.innerHTML = '';
    }
  },

  renderSummaryCards(data) {
    const container = document.getElementById('summary-grid');
    if (!container) return;

    const limitePercent = Math.min(data.limite_percent, 100);
    const limiteColorClass = data.limite_percent > 100 ? 'red' : (data.limite_percent >= 80 ? 'amber' : 'green');

    container.innerHTML = `
      <!-- Renda Total -->
      <div class="summary-card">
        <div>
          <div class="card-label">Renda Total do Mês</div>
          <div class="card-value green">${this.formatMoney(data.total_renda)}</div>
        </div>
        <div class="card-subtext">Fixa: ${this.formatMoney(data.renda_fixa)} + Extras: ${this.formatMoney(data.total_extras)}</div>
      </div>

      <!-- Gastos Totais -->
      <div class="summary-card">
        <div>
          <div class="card-label">Gastos Totais (Mês)</div>
          <div class="card-value red">${this.formatMoney(data.total_gastos)}</div>
        </div>
        <div class="card-subtext">${data.por_categoria ? data.por_categoria.reduce((acc, c) => acc + c.itens.length, 0) : 0} lançamentos</div>
      </div>

      <!-- Limite de Gastos -->
      <div class="summary-card">
        <div>
          <div class="card-label">
            <span>Limite Mensal</span>
            <span style="font-weight: 700; color: var(--${limiteColorClass});">${data.limite_percent}%</span>
          </div>
          <div class="card-value ${limiteColorClass}">${this.formatMoney(data.total_gastos)} / ${this.formatMoney(data.limite_gastos)}</div>
        </div>
        <div class="progress-container">
          <div class="progress-bar ${limiteColorClass}" style="width: ${limitePercent}%;"></div>
        </div>
        <div class="card-subtext" style="margin-top: 6px;">
          ${data.limite_restante >= 0 ? `Resta: ${this.formatMoney(data.limite_restante)}` : `<span style="color:var(--danger)">Estourou: ${this.formatMoney(Math.abs(data.limite_restante))}</span>`}
        </div>
      </div>

      <!-- Contas Fixas -->
      <div class="summary-card">
        <div>
          <div class="card-label">Contas Fixas</div>
          <div class="card-value">${this.formatMoney(data.total_contas_fixas)}</div>
        </div>
        <div class="card-subtext">Pagas: ${this.formatMoney(data.total_contas_fixas_pagas)}</div>
      </div>

      <!-- Saldo Restante Disponível -->
      <div class="summary-card" style="border-color: ${data.saldo_restante >= 0 ? 'var(--success)' : 'var(--danger)'};">
        <div>
          <div class="card-label">Saldo Disponível Final</div>
          <div class="card-value ${data.saldo_restante >= 0 ? 'green' : 'red'}">${this.formatMoney(data.saldo_restante)}</div>
        </div>
        <div class="card-subtext">Renda - Gastos - Fixas - Reserva</div>
      </div>
    `;
  },

  renderSpreadsheet(data) {
    const container = document.getElementById('spreadsheet-content');
    if (!container) return;

    if (!data.por_categoria || data.por_categoria.length === 0) {
      container.innerHTML = '<div style="text-align: center; color: var(--text-muted); padding: 40px;">Nenhum lançamento no mês.</div>';
      return;
    }

    let html = '';
    data.por_categoria.forEach(catGroup => {
      const cat = catGroup.categoria;
      const itens = catGroup.itens;
      const total = catGroup.total;
      const limite = catGroup.limite;

      let limitBadge = '';
      if (limite !== null && limite > 0) {
        const perc = Math.round((total / limite) * 100);
        const cls = perc > 100 ? 'alert' : (perc >= 80 ? 'warn' : 'ok');
        limitBadge = `<span class="category-limit-badge ${cls}">Limite: ${this.formatMoney(total)} / ${this.formatMoney(limite)} (${perc}%)</span>`;
      }

      html += `
        <div class="category-block" id="cat-block-${cat.id}">
          <div class="category-header" onclick="App.toggleCategoryRows(${cat.id})">
            <div class="category-title-group">
              <span class="category-dot" style="background-color: ${this.escapeHtml(cat.cor || '#4f46e5')};"></span>
              <span class="category-name">${this.escapeHtml(cat.nome)}</span>
              <span class="category-count">${itens.length}</span>
              ${limitBadge}
            </div>
            <div class="category-total-group">
              <span class="category-total">${this.formatMoney(total)}</span>
              <button class="btn btn-outline btn-sm" onclick="event.stopPropagation(); App.openNewLancamentoModal(${cat.id})" title="Adicionar nesta categoria">+ Adicionar</button>
            </div>
          </div>

          <div class="table-responsive" id="cat-table-${cat.id}">
            <table class="sheet-table">
              <thead>
                <tr>
                  <th style="width: 100px;">Data</th>
                  <th>Forma</th>
                  <th>Descrição / Observação</th>
                  <th style="text-align: right; width: 120px;">Valor</th>
                  <th style="text-align: center; width: 80px;">Ações</th>
                </tr>
              </thead>
              <tbody>
                ${itens.length === 0 ? '<tr><td colspan="5" style="text-align: center; color: var(--text-muted); padding: 16px;">Nenhum lançamento nesta categoria.</td></tr>' : ''}
                ${itens.map(item => `
                  <tr>
                    <td>
                      ${this.formatDate(item.data_compra)}
                      ${item.revisar ? `<br><span class="badge badge-revisar" onclick="App.openEditLancamentoModal(${item.id})" title="${this.escapeHtml(item.revisar_motivo || 'Revisar lançamento')}">⚠️ Revisar</span>` : ''}
                    </td>
                    <td>
                      <span class="badge badge-card ${item.cartao_tipo === 'debito' ? 'debito' : ''}">
                        ${this.escapeHtml(item.cartao_nome)}
                      </span>
                    </td>
                    <td>
                      ${item.descricao ? this.escapeHtml(item.descricao) : '<span style="color: var(--text-secondary);">-</span>'}
                      ${item.parcelado ? `<span class="badge badge-parcela" style="margin-left: 6px;">${item.parcela_atual}ª de ${item.total_parcelas}</span>` : ''}
                    </td>
                    <td class="tabular-nums" style="text-align: right; font-weight: 700; color: var(--text-primary);">
                      ${this.formatMoney(item.valor)}
                    </td>
                    <td style="text-align: center;">
                      <button class="btn btn-outline btn-icon" style="width: 26px; height: 26px; font-size: 11px;" onclick="App.openEditLancamentoModal(${item.id})" title="Editar">✏️</button>
                      <button class="btn btn-outline btn-icon" style="width: 26px; height: 26px; font-size: 11px; color: var(--danger);" onclick="App.deleteLancamento(${item.id})" title="Excluir">🗑️</button>
                    </td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        </div>
      `;
    });

    container.innerHTML = html;
  },

  toggleCategoryRows(catId) {
    const tableBox = document.getElementById(`cat-table-${catId}`);
    if (tableBox) {
      tableBox.style.display = tableBox.style.display === 'none' ? 'block' : 'none';
    }
  },

  renderResumoTab(data) {
    // 1. Contas Fixas List
    const contasContainer = document.getElementById('contas-fixas-list');
    if (contasContainer) {
      contasContainer.innerHTML = data.contas_fixas.map(cf => `
        <div style="display: flex; align-items: center; justify-content: space-between; padding: 10px 12px; background: var(--bg-card); border: 1px solid var(--border-color); border-radius: var(--radius-sm); margin-bottom: 8px;">
          <div>
            <div style="font-weight: 600;">${this.escapeHtml(cf.nome)}</div>
            <div style="font-size: 12px; color: var(--text-muted);">Vencimento dia ${cf.dia_vencimento} - ${this.formatMoney(cf.valor)}</div>
          </div>
          <div>
            <button class="btn ${cf.pago ? 'btn-secondary' : 'btn-primary'} btn-sm" onclick="App.toggleContaFixa(${cf.id})">
              ${cf.pago ? '✅ Paga' : '⏳ Marcar como Paga'}
            </button>
          </div>
        </div>
      `).join('');
    }

    // 2. Rendas Extras List
    const rendasContainer = document.getElementById('rendas-extras-list');
    if (rendasContainer) {
      if (!data.rendas_extras || data.rendas_extras.length === 0) {
        rendasContainer.innerHTML = '<div style="color: var(--text-muted); font-size: 13px;">Nenhuma renda extra registrada neste mês.</div>';
      } else {
        rendasContainer.innerHTML = data.rendas_extras.map(r => `
          <div style="display: flex; align-items: center; justify-content: space-between; padding: 8px 12px; background: var(--bg-card); border: 1px solid var(--border-color); border-radius: var(--radius-sm); margin-bottom: 8px;">
            <div>
              <div style="font-weight: 600;">${this.escapeHtml(r.origem)}</div>
              <div style="font-size: 12px; color: var(--text-muted);">${this.formatDate(r.data)} ${r.descricao ? '• ' + this.escapeHtml(r.descricao) : ''}</div>
            </div>
            <div style="display: flex; align-items: center; gap: 8px;">
              <span style="font-weight: 700; color: var(--success);">${this.formatMoney(r.valor)}</span>
              <button class="btn btn-outline btn-icon" style="width: 24px; height: 24px; font-size: 10px;" onclick="App.deleteRendaExtra(${r.id})">🗑️</button>
            </div>
          </div>
        `).join('');
      }
    }

    // 3. Gastos por Cartão
    const cartoesContainer = document.getElementById('resumo-cartoes-list');
    if (cartoesContainer) {
      cartoesContainer.innerHTML = data.por_cartao.map(c => `
        <div style="display: flex; align-items: center; justify-content: space-between; padding: 10px 12px; background: var(--bg-card); border: 1px solid var(--border-color); border-radius: var(--radius-sm); margin-bottom: 8px;">
          <div style="display: flex; align-items: center; gap: 8px;">
            <span style="width: 10px; height: 10px; border-radius: 50%; background: ${this.escapeHtml(c.cartao.cor || '#10b981')};"></span>
            <div>
              <div style="font-weight: 600;">${this.escapeHtml(c.cartao.nome)}</div>
              <div style="font-size: 11px; color: var(--text-muted);">${this.escapeHtml(this.formatTipoForma(c.cartao.tipo))} • ${c.qtd} compras</div>
            </div>
          </div>
          <div style="font-weight: 700;">${this.formatMoney(c.total)}</div>
        </div>
      `).join('');
    }

    // 4. Parcelas do mês
    const parcelasContainer = document.getElementById('resumo-parcelas-list');
    if (parcelasContainer) {
      if (!data.parcelas_do_mes || data.parcelas_do_mes.length === 0) {
        parcelasContainer.innerHTML = '<div style="color: var(--text-muted); font-size: 13px;">Nenhuma compra parcelada caindo neste mês.</div>';
      } else {
        parcelasContainer.innerHTML = data.parcelas_do_mes.map(p => `
          <div style="display: flex; align-items: center; justify-content: space-between; padding: 10px 12px; background: var(--bg-card); border: 1px solid var(--border-color); border-radius: var(--radius-sm); margin-bottom: 8px;">
            <div>
              <div style="font-weight: 600;">${this.escapeHtml(p.categoria_nome)} - ${this.escapeHtml(p.descricao || 'Parcelado')}</div>
              <div style="font-size: 12px; color: var(--text-muted);">
                ${this.escapeHtml(p.cartao_nome)} • Parcela ${p.parcela_atual} de ${p.total_parcelas}
                ${p.parcela_atual === p.total_parcelas ? '<strong style="color: var(--success); margin-left: 4px;">(Última!)</strong>' : `<span style="margin-left: 4px;">(Faltam ${p.total_parcelas - p.parcela_atual})</span>`}
              </div>
            </div>
            <div class="tabular-nums" style="font-weight: 700; color: var(--text-primary);">${this.formatMoney(p.valor)}</div>
          </div>
        `).join('');
      }
    }
  },

  async renderMetas() {
    const data = this.state.monthData;
    if (!data) return;

    // 1. Meta Viver no Débito
    const containerDebito = document.getElementById('meta-debito-content');
    if (containerDebito) {
      const debitoTotal = data.por_cartao.filter(c => c.cartao.tipo === 'debito').reduce((a, b) => a + b.total, 0);
      const creditoTotal = data.por_cartao.filter(c => c.cartao.tipo === 'credito').reduce((a, b) => a + b.total, 0);
      const total = debitoTotal + creditoTotal;
      const debitoPercent = total > 0 ? Math.round((debitoTotal / total) * 100) : 0;

      containerDebito.innerHTML = `
        <div style="background: var(--bg-card); border: 1px solid var(--border-color); border-radius: var(--radius-md); padding: 16px; margin-bottom: 20px;">
          <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px;">
            <div style="font-weight: 700; font-size: 16px;">Meta: Viver pagando tudo no débito</div>
            <span class="badge ${debitoPercent >= 50 ? 'badge-card debito' : 'badge-revisar'}">${debitoPercent}% no Débito</span>
          </div>
          <p style="font-size: 13px; color: var(--text-muted); margin-bottom: 12px;">
            O app monitora todos os lançamentos e te avisa sempre que comprar no crédito, ajudando a migrar seus hábitos para o débito/dinheiro.
          </p>
          <div class="progress-container" style="height: 10px;">
            <div class="progress-bar green" style="width: ${debitoPercent}%;"></div>
          </div>
          <div style="display: flex; justify-content: space-between; font-size: 12px; margin-top: 8px; color: var(--text-muted);">
            <span>No Débito: <strong>${this.formatMoney(debitoTotal)}</strong></span>
            <span>No Crédito: <strong style="color: var(--danger);">${this.formatMoney(creditoTotal)}</strong></span>
          </div>
        </div>
      `;
    }

    // 2. Meta Quitar Dívidas
    const dividas = await API.getDividas();
    const containerDividas = document.getElementById('dividas-list-content');
    if (containerDividas) {
      if (dividas.length === 0) {
        containerDividas.innerHTML = '<div style="color: var(--text-muted); padding: 20px 0;">Nenhuma dívida cadastrada. Parabéns ou clique em "+ Nova Dívida" para acompanhar!</div>';
      } else {
        this.state.dividasList = dividas;
        containerDividas.innerHTML = dividas.map(d => `
          <div style="background: var(--bg-card); border: 1px solid var(--border-color); border-radius: var(--radius-md); padding: 16px; margin-bottom: 12px;">
            <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 6px;">
              <div style="font-weight: 700; font-size: 15px;">${this.escapeHtml(d.credor)}</div>
              <span class="badge ${d.status === 'quitada' ? 'badge-card debito' : 'badge-revisar'}">${d.status === 'quitada' ? 'Quitada 🎉' : 'Em Aberto'}</span>
            </div>
            <div style="font-size: 13px; color: var(--text-muted); margin-bottom: 8px;">
              Total: ${this.formatMoney(d.valor_total)} • Já Pago: ${this.formatMoney(d.valor_pago)} • Restante: <strong style="color: var(--danger);">${this.formatMoney(d.saldo_devedor)}</strong>
            </div>
            <div class="progress-container" style="height: 8px;">
              <div class="progress-bar green" style="width: ${Math.min(d.percentual_pago, 100)}%;"></div>
            </div>
            <div style="display: flex; justify-content: space-between; align-items: center; margin-top: 10px;">
              <span style="font-size: 12px; color: var(--text-muted);">${d.percentual_pago}% pago</span>
              <div>
                <button class="btn btn-outline btn-sm" onclick="App.openPagarDividaModalById(${d.id})">Registrar Pagamento</button>
                <button class="btn btn-outline btn-icon" style="width: 28px; height: 28px;" onclick="App.deleteDivida(${d.id})">🗑️</button>
              </div>
            </div>
          </div>
        `).join('');
      }
    }

    // 3. Reserva Financeira
    const resData = await API.getReserva();
    const containerReserva = document.getElementById('reserva-content');
    if (containerReserva) {
      containerReserva.innerHTML = `
        <div style="background: var(--bg-card); border: 1px solid var(--border-color); border-radius: var(--radius-md); padding: 16px;">
          <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px;">
            <div style="font-weight: 700; font-size: 16px;">Reserva de Emergência</div>
            <button class="btn btn-primary btn-sm" onclick="App.openReservaMovModal()">+ Guardar / Retirar</button>
          </div>
          <div style="font-size: 24px; font-weight: 800; color: var(--success); margin: 8px 0;">
            ${this.formatMoney(resData.saldo)}
          </div>
          <div style="font-size: 13px; color: var(--text-muted); margin-bottom: 10px;">
            Meta: ${this.formatMoney(resData.meta)} (${resData.percentual}% alcançado)
            • <em>O dinheiro da reserva não é gasto de consumo, mas reduz o saldo disponível.</em>
          </div>
          <div class="progress-container" style="height: 8px;">
            <div class="progress-bar green" style="width: ${Math.min(resData.percentual, 100)}%;"></div>
          </div>
          
          <div style="margin-top: 16px;">
            <div style="font-weight: 600; font-size: 14px; margin-bottom: 8px;">Últimas Movimentações</div>
            ${resData.movimentacoes.length === 0 ? '<div style="color: var(--text-muted); font-size: 12px;">Nenhuma movimentação.</div>' : ''}
            ${resData.movimentacoes.slice(0, 5).map(m => `
              <div style="display: flex; justify-content: space-between; font-size: 13px; padding: 6px 0; border-bottom: 1px solid var(--border-color);">
                <span>${m.tipo === 'deposito' ? '🟢 Depósito' : '🔴 Retirada'} - ${this.escapeHtml(m.descricao || 'Reserva')} (${this.formatDate(m.data)})</span>
                <span style="font-weight: 600; color: ${m.tipo === 'deposito' ? 'var(--success)' : 'var(--danger)'};">
                  ${m.tipo === 'deposito' ? '+' : '-'}${this.formatMoney(m.valor)}
                </span>
              </div>
            `).join('')}
          </div>
        </div>
      `;
    }
  },

  async renderEstatisticas() {
    const stats = await API.getEstatisticas();
    if (!stats || !stats.stats_por_mes) return;

    const curStats = stats.stats_por_mes[this.state.currentMonth];
    
    // 1. Categoria que mais cresceu
    const growBox = document.getElementById('stat-growth-highlight');
    if (growBox) {
      if (stats.categoria_que_mais_cresceu) {
        const c = stats.categoria_que_mais_cresceu;
        growBox.innerHTML = `
          <div class="alert-banner warning" style="margin-bottom: 16px;">
            <span style="font-size: 20px;">📈</span>
            <div>
              <strong>Categoria em Destaque: Maior Aumento de Gastos</strong><br>
              A categoria <strong>${c.categoria}</strong> foi a que mais cresceu de ${c.mes_anterior} para ${c.mes_atual}:
              subiu <strong>+${this.formatMoney(c.diferenca)}</strong> (+${c.percentual_crescimento}%).
            </div>
          </div>
        `;
        growBox.style.display = 'block';
      } else {
        growBox.style.display = 'none';
      }
    }

    if (curStats) {
      this._lastStats = stats;
      this._lastCurStats = curStats;
      // 2. Donut Chart (Gastos por Categoria)
      Charts.renderDonut('chart-donut-categories', curStats.categorias, curStats.total_gasto);

      // 3. Bar Chart (Gastos por Cartão)
      Charts.renderBarChart('chart-bars-cards', curStats.cartoes);

      // 4. Line Chart (Gastos por Dia do Mês)
      Charts.renderDailyChart('chart-daily-spending', curStats.dias);

      // 5. Month Comparison Chart
      Charts.renderMonthComparison('chart-month-comparison', stats.meses, stats.stats_por_mes);

      // 6. Ranking Table (Ticket Médio e % Total)
      const rankingContainer = document.getElementById('stat-ranking-table');
      if (rankingContainer) {
        rankingContainer.innerHTML = curStats.categorias.map((cat, idx) => `
          <tr>
            <td><strong>#${idx + 1}</strong></td>
            <td>
              <span style="display: inline-block; width: 8px; height: 8px; border-radius: 50%; background: ${this.escapeHtml(cat.cor)}; margin-right: 6px;"></span>
              ${this.escapeHtml(cat.nome)}
            </td>
            <td style="text-align: right; font-weight: 700;">${this.formatMoney(cat.total)}</td>
            <td style="text-align: right;">${cat.percentual}%</td>
            <td style="text-align: right;">${cat.qtd}x</td>
            <td style="text-align: right; color: var(--text-muted);">${this.formatMoney(cat.ticket_medio)}</td>
          </tr>
        `).join('');
      }
    }
  },

  refreshChartsForTheme() {
    if (this._lastCurStats && this._lastStats) {
      Charts.renderDonut('chart-donut-categories', this._lastCurStats.categorias, this._lastCurStats.total_gasto);
      Charts.renderBarChart('chart-bars-cards', this._lastCurStats.cartoes);
      Charts.renderDailyChart('chart-daily-spending', this._lastCurStats.dias);
      Charts.renderMonthComparison('chart-month-comparison', this._lastStats.meses, this._lastStats.stats_por_mes);
    }
  },

  async renderAjustes() {
    const me = await API.getMe();
    
    const emailInput = document.getElementById('cfg-email');
    if (emailInput) emailInput.value = me.email || '';

    const hostInput = document.getElementById('cfg-smtp-host');
    if (hostInput) hostInput.value = me.smtp_host || '';

    const portInput = document.getElementById('cfg-smtp-port');
    if (portInput) portInput.value = me.smtp_port || '587';

    const userInput = document.getElementById('cfg-smtp-user');
    if (userInput) userInput.value = me.smtp_user || '';

    const sslCheck = document.getElementById('cfg-smtp-ssl');
    if (sslCheck) sslCheck.checked = me.smtp_ssl || false;

    const providerSelect = document.getElementById('cfg-email-provider');
    if (providerSelect) {
      providerSelect.value = me.email_provider || 'smtp';
      const isResend = providerSelect.value === 'resend';
      const smtpBox = document.getElementById('smtp-config-fields');
      const resendBox = document.getElementById('resend-config-fields');
      if (smtpBox) smtpBox.style.display = isResend ? 'none' : 'block';
      if (resendBox) resendBox.style.display = isResend ? 'block' : 'none';
    }

    const diasInput = document.getElementById('cfg-dias-aviso');
    if (diasInput) diasInput.value = me.dias_aviso_vencimento || '3,0';

    const guideDetails = document.getElementById('email-guide-details');
    if (guideDetails) {
      if (me.email_configured) {
        guideDetails.removeAttribute('open');
      } else {
        guideDetails.setAttribute('open', '');
      }
    }
    this.updateEmailStatusUI(!!me.email_configured, me.last_email_test_at || '');

    const alertaDebitoCheck = document.getElementById('cfg-alerta-debito');
    if (alertaDebitoCheck) alertaDebitoCheck.checked = me.alerta_meta_debito !== false;

    // Renderizar lista de Formas de Pagamento
    await this.renderFormasPagamentoList();
  },

  updateEmailStatusUI(configured, lastTestAt) {
    const statusEl = document.getElementById('email-config-status');
    if (!statusEl) return;
    if (!configured) {
      statusEl.textContent = 'E-mail ainda não configurado';
      statusEl.style.background = 'var(--bg-surface-alt)';
      statusEl.style.color = 'var(--text-secondary)';
    } else if (lastTestAt) {
      statusEl.textContent = `Último teste: OK em ${lastTestAt}`;
      statusEl.style.background = 'var(--income-bg)';
      statusEl.style.color = 'var(--income)';
    } else {
      statusEl.textContent = 'Configurado, faça o teste';
      statusEl.style.background = 'var(--warning-bg)';
      statusEl.style.color = 'var(--warning)';
    }
  },

  applyGmailPreset(port, useSsl) {
    const providerSelect = document.getElementById('cfg-email-provider');
    if (providerSelect) providerSelect.value = 'smtp';
    const smtpBox = document.getElementById('smtp-config-fields');
    const resendBox = document.getElementById('resend-config-fields');
    if (smtpBox) smtpBox.style.display = 'block';
    if (resendBox) resendBox.style.display = 'none';

    const hostInput = document.getElementById('cfg-smtp-host');
    const portInput = document.getElementById('cfg-smtp-port');
    const sslCheck = document.getElementById('cfg-smtp-ssl');
    if (hostInput) hostInput.value = 'smtp.gmail.com';
    if (portInput) portInput.value = String(port);
    if (sslCheck) sslCheck.checked = !!useSsl;
    this.showToast(`Modelo Gmail (${port}${useSsl ? ' com SSL' : ''}) aplicado! Informe seu usuário e Senha de App.`, 'info');
  },

  async renderFormasPagamentoList() {
    const container = document.getElementById('formas-pagamento-list');
    if (!container) return;

    try {
      this.state.cards = await API.getFormasPagamento();
    } catch (e) {}

    const list = this.state.cards || [];
    if (list.length === 0) {
      container.innerHTML = '<div style="color: var(--text-muted); font-size: 13px;">Nenhuma forma de pagamento cadastrada.</div>';
      return;
    }

    container.innerHTML = list.map(c => {
      const ativo = c.ativo !== 0;
      const isCredito = c.tipo === 'credito';
      const detalhes = isCredito
        ? `Fech. dia ${c.dia_fechamento || 1} • Venc. dia ${c.dia_vencimento || 10}${c.limite > 0 ? ` • Limite ${this.formatMoney(c.limite)}` : ''}`
        : this.formatTipoForma(c.tipo);

      return `
        <div class="surface-box-muted" style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; ${ativo ? '' : 'opacity: 0.55;'}">
          <div style="display: flex; align-items: center; gap: 10px;">
            <span style="width: 12px; height: 12px; border-radius: 50%; background: ${c.cor || 'var(--accent)'}; display: inline-block;"></span>
            <div>
              <div style="font-size: 14px; font-weight: 600;">
                ${this.escapeHtml(c.nome)}
                <span class="badge badge-card" style="margin-left: 6px; font-size: 11px;">${this.escapeHtml(this.formatTipoForma(c.tipo))}</span>
                ${!ativo ? '<span class="badge" style="margin-left: 4px; font-size: 11px; background: var(--expense-bg); color: var(--expense);">Inativa</span>' : ''}
              </div>
              <div style="font-size: 12px; color: var(--text-muted);">${detalhes}</div>
            </div>
          </div>
          <div style="display: flex; gap: 6px;">
            <button class="btn btn-outline btn-sm" onclick="App.openEditFormaPagamentoModal(${c.id})">✏️ Editar</button>
            ${ativo
              ? `<button class="btn btn-outline btn-sm" style="color: var(--danger);" onclick="App.deactivateFormaPagamento(${c.id})">Desativar</button>`
              : `<button class="btn btn-outline btn-sm" style="color: var(--success);" onclick="App.reactivateFormaPagamento(${c.id})">Reativar</button>`
            }
          </div>
        </div>
      `;
    }).join('');
  },

  openNovaFormaPagamentoModal() {
    document.getElementById('modal-forma-title').innerText = 'Nova Forma de Pagamento';
    document.getElementById('fp-id').value = '';
    document.getElementById('fp-nome').value = '';
    document.getElementById('fp-tipo').value = 'credito';
    document.getElementById('fp-cor').value = '#4f46e5';
    document.getElementById('fp-fechamento').value = '';
    document.getElementById('fp-vencimento').value = '';
    document.getElementById('fp-limite').value = '';
    this.onFormaTipoChange();
    this.toggleModal('modal-forma-pagamento', true);
  },

  openEditFormaPagamentoModal(id) {
    const fp = (this.state.cards || []).find(c => c.id === id);
    if (!fp) return;
    document.getElementById('modal-forma-title').innerText = 'Editar Forma de Pagamento';
    document.getElementById('fp-id').value = fp.id;
    document.getElementById('fp-nome').value = fp.nome || '';
    document.getElementById('fp-tipo').value = fp.tipo || 'outro';
    document.getElementById('fp-cor').value = fp.cor || '#4f46e5';
    document.getElementById('fp-fechamento').value = fp.dia_fechamento || '';
    document.getElementById('fp-vencimento').value = fp.dia_vencimento || '';
    document.getElementById('fp-limite').value = fp.limite > 0 ? fp.limite : '';
    this.onFormaTipoChange();
    this.toggleModal('modal-forma-pagamento', true);
  },

  onFormaTipoChange() {
    const tipo = document.getElementById('fp-tipo').value;
    const box = document.getElementById('fp-credito-fields');
    if (box) box.style.display = tipo === 'credito' ? 'block' : 'none';
  },

  async saveFormaPagamento() {
    const id = document.getElementById('fp-id').value;
    const nome = document.getElementById('fp-nome').value.trim();
    const tipo = document.getElementById('fp-tipo').value;
    const cor = document.getElementById('fp-cor').value;
    const dia_fechamento = parseInt(document.getElementById('fp-fechamento').value, 10) || 1;
    const dia_vencimento = parseInt(document.getElementById('fp-vencimento').value, 10) || 10;
    const limite = parseFloat(document.getElementById('fp-limite').value) || 0.0;

    if (!nome) {
      this.showToast('Informe o nome da forma de pagamento.', 'danger');
      return;
    }

    const payload = { nome, tipo, cor };
    if (tipo === 'credito') {
      payload.dia_fechamento = dia_fechamento;
      payload.dia_vencimento = dia_vencimento;
      payload.limite = limite;
    }

    try {
      if (id) {
        await API.updateFormaPagamento(id, payload);
        this.showToast('Forma de pagamento atualizada!', 'success');
      } else {
        await API.createFormaPagamento(payload);
        this.showToast('Forma de pagamento criada!', 'success');
      }
      this.toggleModal('modal-forma-pagamento', false);
      await this.renderFormasPagamentoList();
      this.renderQuickEntrySelects();
    } catch (err) {
      this.showToast(err.message || 'Erro ao salvar forma de pagamento.', 'danger');
    }
  },

  async deactivateFormaPagamento(id) {
    if (!confirm('Deseja desativar esta forma de pagamento?')) return;
    try {
      await API.deleteFormaPagamento(id);
      this.showToast('Forma de pagamento desativada!', 'success');
      await this.renderFormasPagamentoList();
      this.renderQuickEntrySelects();
    } catch (err) {
      this.showToast(err.message || 'Erro ao desativar.', 'danger');
    }
  },

  async reactivateFormaPagamento(id) {
    try {
      await API.updateFormaPagamento(id, { ativo: 1 });
      this.showToast('Forma de pagamento reativada!', 'success');
      await this.renderFormasPagamentoList();
      this.renderQuickEntrySelects();
    } catch (err) {
      this.showToast(err.message || 'Erro ao reativar.', 'danger');
    }
  },

  // ==================== COMPRAS FUTURAS ====================
  async renderComprasFuturas() {
    try {
      const data = await API.getComprasFuturas();
      this.state.comprasFuturas = data;
    } catch (err) {
      this.showToast('Erro ao carregar compras futuras.', 'danger');
      return;
    }

    const data = this.state.comprasFuturas || { pendentes: [], comprados: [], total_pendente: 0, totais_por_mes: [] };

    const totalEl = document.getElementById('compras-total-pendente');
    if (totalEl) totalEl.innerText = this.formatMoney(data.total_pendente);

    const mesesEl = document.getElementById('compras-totais-mes');
    if (mesesEl) {
      if (!data.totais_por_mes || data.totais_por_mes.length === 0) {
        mesesEl.innerHTML = '<span style="font-size: 13px; color: var(--text-muted);">Nenhum item pendente.</span>';
      } else {
        mesesEl.innerHTML = data.totais_por_mes.map(m => {
          const label = m.mes_previsto ? this.escapeHtml(m.mes_previsto) : 'Sem mês definido';
          return `
            <div class="surface-box-muted" style="padding: 8px 12px;">
              <div style="font-size: 11px; color: var(--text-secondary);">${label}</div>
              <div class="tabular-nums" style="font-size: 15px; font-weight: 700; color: var(--text-primary);">${this.formatMoney(m.total)}</div>
            </div>
          `;
        }).join('');
      }
    }

    const prioBadge = (p) => {
      if (!p) return '';
      const cfg = {
        alta: { label: 'Alta', bg: 'var(--expense-bg)', color: 'var(--expense)' },
        media: { label: 'Média', bg: 'var(--warning-bg)', color: 'var(--warning)' },
        baixa: { label: 'Baixa', bg: 'var(--income-bg)', color: 'var(--income)' }
      }[p];
      if (!cfg) return '';
      return `<span class="badge" style="background: ${cfg.bg}; color: ${cfg.color}; font-size: 11px;">${cfg.label}</span>`;
    };

    const pendEl = document.getElementById('compras-pendentes-list');
    if (pendEl) {
      if (!data.pendentes || data.pendentes.length === 0) {
        pendEl.innerHTML = '<div style="color: var(--text-secondary); font-size: 13px;">Nenhuma compra futura planejada.</div>';
      } else {
        pendEl.innerHTML = data.pendentes.map(item => {
          const safeNome = this.escapeHtml(item.nome);
          const safeObs = this.escapeHtml(item.observacao);
          const safeMes = this.escapeHtml(item.mes_previsto);
          const safeUrl = this.sanitizeUrl(item.link);
          const linkHtml = safeUrl
            ? `<a href="${this.escapeHtml(safeUrl)}" target="_blank" rel="noopener noreferrer" class="accent-link" style="font-size: 12px;">🔗 Ver link</a>`
            : '';

          return `
            <div class="surface-box-muted" style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px;">
              <div>
                <div style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap;">
                  <strong style="font-size: 15px;">${safeNome}</strong>
                  ${prioBadge(item.prioridade)}
                  ${safeMes ? `<span class="badge badge-card" style="font-size: 11px;">📅 ${safeMes}</span>` : ''}
                </div>
                <div style="font-size: 13px; color: var(--text-secondary); margin-top: 4px; display: flex; flex-wrap: wrap; gap: 10px; align-items: center;">
                  <span>Estimado: <strong class="tabular-nums" style="color: var(--text-primary);">${this.formatMoney(item.valor_estimado)}</strong></span>
                  ${linkHtml}
                  ${safeObs ? `<span>• ${safeObs}</span>` : ''}
                </div>
              </div>
              <div style="display: flex; gap: 6px; flex-wrap: wrap;">
                <button class="btn btn-primary btn-sm" onclick="App.openComprarModal(${item.id})">✅ Marcar como comprado</button>
                <button class="btn btn-outline btn-sm" onclick="App.openEditCompraFuturaModal(${item.id})">✏️</button>
                <button class="btn btn-outline btn-sm" style="color: var(--danger);" onclick="App.deleteCompraFutura(${item.id})">🗑️</button>
              </div>
            </div>
          `;
        }).join('');
      }
    }

    const compEl = document.getElementById('compras-comprados-list');
    if (compEl) {
      if (!data.comprados || data.comprados.length === 0) {
        compEl.innerHTML = '<div style="color: var(--text-secondary); font-size: 13px;">Nenhum item comprado ainda.</div>';
      } else {
        compEl.innerHTML = data.comprados.map(item => {
          const safeNome = this.escapeHtml(item.nome);
          const safeObs = this.escapeHtml(item.observacao);
          const safeUrl = this.sanitizeUrl(item.link);
          const linkHtml = safeUrl
            ? `<a href="${this.escapeHtml(safeUrl)}" target="_blank" rel="noopener noreferrer" class="accent-link" style="font-size: 12px;">🔗 Ver link</a>`
            : '';

          return `
            <div class="surface-box-muted" style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px; padding: 10px 12px; opacity: 0.85;">
              <div>
                <div style="font-weight: 600;">✅ ${safeNome}</div>
                <div style="font-size: 12px; color: var(--text-muted); margin-top: 2px; display: flex; flex-wrap: wrap; gap: 10px;">
                  <span>Valor final: <strong style="color: var(--success);">${this.formatMoney(item.valor_final != null ? item.valor_final : item.valor_estimado)}</strong></span>
                  ${item.data_compra ? `<span>• Data: ${this.formatDate(item.data_compra)}</span>` : ''}
                  ${linkHtml}
                  ${safeObs ? `<span>• ${safeObs}</span>` : ''}
                </div>
              </div>
              <button class="btn btn-outline btn-sm" style="color: var(--danger);" onclick="App.deleteCompraFutura(${item.id})" title="Remover do histórico">🗑️</button>
            </div>
          `;
        }).join('');
      }
    }
  },

  openNovaCompraFuturaModal() {
    document.getElementById('modal-cfut-title').innerText = 'Nova Compra Futura';
    document.getElementById('cfut-id').value = '';
    document.getElementById('cfut-nome').value = '';
    document.getElementById('cfut-valor').value = '';
    document.getElementById('cfut-mes').value = '';
    document.getElementById('cfut-prioridade').value = '';
    document.getElementById('cfut-link').value = '';
    document.getElementById('cfut-obs').value = '';
    this.toggleModal('modal-compra-futura', true);
  },

  openEditCompraFuturaModal(id) {
    const item = (this.state.comprasFuturas?.pendentes || []).find(i => i.id === id);
    if (!item) return;
    document.getElementById('modal-cfut-title').innerText = 'Editar Compra Futura';
    document.getElementById('cfut-id').value = item.id;
    document.getElementById('cfut-nome').value = item.nome || '';
    document.getElementById('cfut-valor').value = item.valor_estimado ?? '';
    document.getElementById('cfut-mes').value = item.mes_previsto || '';
    document.getElementById('cfut-prioridade').value = item.prioridade || '';
    document.getElementById('cfut-link').value = item.link || '';
    document.getElementById('cfut-obs').value = item.observacao || '';
    this.toggleModal('modal-compra-futura', true);
  },

  async saveCompraFutura() {
    const id = document.getElementById('cfut-id').value;
    const nome = document.getElementById('cfut-nome').value.trim();
    const valor_estimado = parseFloat(document.getElementById('cfut-valor').value);
    const mes_previsto = document.getElementById('cfut-mes').value.trim();
    const prioridade = document.getElementById('cfut-prioridade').value;
    const linkRaw = document.getElementById('cfut-link').value.trim();
    const observacao = document.getElementById('cfut-obs').value.trim();

    if (!nome || isNaN(valor_estimado) || valor_estimado < 0) {
      this.showToast('Informe o nome e um valor estimado válido.', 'danger');
      return;
    }

    if (linkRaw && !this.sanitizeUrl(linkRaw)) {
      this.showToast('Link inválido: use apenas URLs http:// ou https://.', 'danger');
      return;
    }

    const payload = { nome, valor_estimado, mes_previsto, prioridade, link: linkRaw, observacao };
    try {
      if (id) {
        await API.updateCompraFutura(id, payload);
        this.showToast('Compra futura atualizada!', 'success');
      } else {
        await API.createCompraFutura(payload);
        this.showToast('Compra futura adicionada!', 'success');
      }
      this.toggleModal('modal-compra-futura', false);
      await this.renderComprasFuturas();
    } catch (err) {
      this.showToast(err.message || 'Erro ao salvar compra futura.', 'danger');
    }
  },

  async deleteCompraFutura(id) {
    if (!confirm('Deseja excluir esta compra futura?')) return;
    try {
      await API.deleteCompraFutura(id);
      this.showToast('Compra futura excluída!', 'success');
      await this.renderComprasFuturas();
    } catch (err) {
      this.showToast(err.message || 'Erro ao excluir.', 'danger');
    }
  },

  openComprarModal(id) {
    const item = (this.state.comprasFuturas?.pendentes || []).find(i => i.id === id);
    if (!item) return;

    document.getElementById('comprar-id').value = item.id;
    document.getElementById('comprar-nome-display').innerText = item.nome;
    document.getElementById('comprar-valor').value = item.valor_estimado || '';
    document.getElementById('comprar-data').value = new Date().toISOString().slice(0, 10);

    const catSelect = document.getElementById('comprar-categoria');
    catSelect.innerHTML = (this.state.categories || []).map(c =>
      `<option value="${c.id}">${this.escapeHtml(c.nome)}</option>`
    ).join('');

    const activeCards = (this.state.cards || []).filter(c => c.ativo !== 0);
    const cardSelect = document.getElementById('comprar-cartao');
    cardSelect.innerHTML = activeCards.map(c =>
      `<option value="${c.id}">${this.escapeHtml(c.nome)} (${this.formatTipoForma(c.tipo)})</option>`
    ).join('');

    document.getElementById('comprar-parcelado').checked = false;
    document.getElementById('comprar-parcelas-options').style.display = 'none';
    document.getElementById('comprar-num-parcelas').value = 2;
    document.getElementById('comprar-tipo-valor').value = 'total';

    this.onComprarCartaoChange();
    this.toggleModal('modal-comprar-futura', true);
  },

  onComprarCartaoChange() {
    const wrapper = document.getElementById('comprar-parcelas-wrapper');
    const cardSelect = document.getElementById('comprar-cartao');
    if (!wrapper || !cardSelect) return;
    const cardId = parseInt(cardSelect.value, 10);
    const card = (this.state.cards || []).find(c => c.id === cardId);
    const isCredito = card && card.tipo === 'credito';
    wrapper.style.display = isCredito ? 'block' : 'none';
    if (!isCredito) {
      document.getElementById('comprar-parcelado').checked = false;
      document.getElementById('comprar-parcelas-options').style.display = 'none';
    }
  },

  onComprarParceladoChange() {
    const chk = document.getElementById('comprar-parcelado');
    const opts = document.getElementById('comprar-parcelas-options');
    if (chk && opts) {
      opts.style.display = chk.checked ? 'block' : 'none';
    }
  },

  async confirmarCompraFutura() {
    const id = document.getElementById('comprar-id').value;
    const valor_final = parseFloat(document.getElementById('comprar-valor').value);
    const data_compra = document.getElementById('comprar-data').value;
    const categoria_id = parseInt(document.getElementById('comprar-categoria').value, 10);
    const cartao_id = parseInt(document.getElementById('comprar-cartao').value, 10);
    const mes_ref = data_compra ? data_compra.slice(0, 7) : this.state.currentMonth;

    const card = (this.state.cards || []).find(c => c.id === cartao_id);
    const isCredito = card && card.tipo === 'credito';
    const parcelado = isCredito && document.getElementById('comprar-parcelado').checked ? 1 : 0;
    const total_parcelas = parcelado ? (parseInt(document.getElementById('comprar-num-parcelas').value, 10) || 2) : 1;
    const tipo_valor = parcelado ? document.getElementById('comprar-tipo-valor').value : 'total';

    if (!id || isNaN(valor_final) || valor_final <= 0 || !data_compra || !categoria_id || !cartao_id) {
      this.showToast('Preencha todos os campos obrigatórios.', 'danger');
      return;
    }

    try {
      const res = await API.comprarCompraFutura(id, {
        valor_final, data_compra, mes_ref, categoria_id, cartao_id,
        parcelado, total_parcelas, tipo_valor
      });
      this.toggleModal('modal-comprar-futura', false);
      if (res.alerta_meta_debito) {
        this.showCreditCardWarning(res.cartao_nome || (card ? card.nome : 'Crédito'));
      } else {
        this.showToast('Compra registrada nos lançamentos!', 'success');
      }
      await this.renderComprasFuturas();
      await this.loadInitialData();
    } catch (err) {
      this.showToast(err.message || 'Erro ao confirmar compra.', 'danger');
    }
  },

  // Modal Handlers
  openNewLancamentoModal(prefillCategoriaId = null) {
    this.state.editingLancamentoId = null;
    document.getElementById('modal-lancamento-title').innerText = 'Novo Lançamento';
    
    // Fill categories
    const catSelect = document.getElementById('lanc-categoria');
    catSelect.innerHTML = this.state.categories.map(c => 
      `<option value="${c.id}" ${prefillCategoriaId === c.id ? 'selected' : ''}>${this.escapeHtml(c.nome)}</option>`
    ).join('');

    // Fill payment methods (only active)
    const activeCards = (this.state.cards || []).filter(c => c.ativo !== 0);
    const cardSelect = document.getElementById('lanc-cartao');
    cardSelect.innerHTML = activeCards.map(c => 
      `<option value="${c.id}" data-tipo="${this.escapeHtml(c.tipo)}">${this.escapeHtml(c.nome)} (${this.escapeHtml(this.formatTipoForma(c.tipo))})</option>`
    ).join('');

    document.getElementById('lanc-mes-ref').value = this.state.currentMonth;
    document.getElementById('lanc-data').value = new Date().toISOString().slice(0, 10);
    document.getElementById('lanc-valor').value = '';
    document.getElementById('lanc-descricao').value = '';
    document.getElementById('lanc-parcelado').checked = false;
    document.getElementById('parcelas-options').style.display = 'none';
    document.getElementById('lanc-revisar').checked = false;
    document.getElementById('lanc-revisar-motivo').value = '';

    this.onLancCartaoChange();
    this.toggleModal('modal-lancamento', true);
  },

  onLancCartaoChange() {
    const wrapper = document.getElementById('lanc-parcelas-wrapper');
    const cardSelect = document.getElementById('lanc-cartao');
    if (!wrapper || !cardSelect) return;
    if (this.state.editingLancamentoId) {
      wrapper.style.display = 'none';
      return;
    }
    const cardId = parseInt(cardSelect.value, 10);
    const card = (this.state.cards || []).find(c => c.id === cardId);
    const isCredito = card && card.tipo === 'credito';
    wrapper.style.display = isCredito ? 'block' : 'none';
    if (!isCredito) {
      const chk = document.getElementById('lanc-parcelado');
      if (chk) chk.checked = false;
      const opts = document.getElementById('parcelas-options');
      if (opts) opts.style.display = 'none';
    }
  },

  openEditLancamentoModal(id) {
    this.state.editingLancamentoId = id;
    const data = this.state.monthData;
    let item = null;
    
    // Find item
    for (const group of data.por_categoria) {
      const found = group.itens.find(i => i.id === id);
      if (found) { item = found; break; }
    }
    if (!item) return;

    document.getElementById('modal-lancamento-title').innerText = 'Editar Lançamento';
    
    const catSelect = document.getElementById('lanc-categoria');
    catSelect.innerHTML = this.state.categories.map(c => 
      `<option value="${c.id}" ${item.categoria_id === c.id ? 'selected' : ''}>${this.escapeHtml(c.nome)}</option>`
    ).join('');

    const cardSelect = document.getElementById('lanc-cartao');
    const visibleCards = (this.state.cards || []).filter(c => c.ativo !== 0 || c.id === item.cartao_id);
    cardSelect.innerHTML = visibleCards.map(c => 
      `<option value="${c.id}" ${item.cartao_id === c.id ? 'selected' : ''}>${this.escapeHtml(c.nome)} (${this.escapeHtml(this.formatTipoForma(c.tipo))})</option>`
    ).join('');

    document.getElementById('lanc-mes-ref').value = item.mes_ref;
    document.getElementById('lanc-data').value = item.data_compra || '';
    document.getElementById('lanc-valor').value = item.valor;
    document.getElementById('lanc-descricao').value = item.descricao || '';
    document.getElementById('lanc-parcelado').checked = false;
    document.getElementById('parcelas-options').style.display = 'none';
    const wrapper = document.getElementById('lanc-parcelas-wrapper');
    if (wrapper) wrapper.style.display = 'none';
    document.getElementById('lanc-revisar').checked = item.revisar === 1;
    document.getElementById('lanc-revisar-motivo').value = item.revisar_motivo || '';

    this.toggleModal('modal-lancamento', true);
  },

  async saveLancamento() {
    const mes_ref = document.getElementById('lanc-mes-ref').value;
    const data_compra = document.getElementById('lanc-data').value || null;
    const categoria_id = parseInt(document.getElementById('lanc-categoria').value, 10);
    const cartao_id = parseInt(document.getElementById('lanc-cartao').value, 10);
    const valor = parseFloat(document.getElementById('lanc-valor').value);
    const descricao = document.getElementById('lanc-descricao').value;
    const revisar = document.getElementById('lanc-revisar').checked ? 1 : 0;
    const revisar_motivo = document.getElementById('lanc-revisar-motivo').value;

    const parcelado = document.getElementById('lanc-parcelado').checked;
    const total_parcelas = parseInt(document.getElementById('lanc-num-parcelas').value, 10) || 1;
    const tipo_valor = document.getElementById('lanc-tipo-valor').value;

    if (!categoria_id || !cartao_id || isNaN(valor) || valor <= 0) {
      this.showToast('Preencha os campos obrigatórios corretamente.', 'danger');
      return;
    }

    try {
      if (this.state.editingLancamentoId) {
        await API.updateLancamento(this.state.editingLancamentoId, {
          mes_ref, data_compra, categoria_id, cartao_id, valor, descricao, revisar, revisar_motivo
        });
        this.showToast('Lançamento atualizado!', 'success');
      } else {
        const res = await API.createLancamento({
          mes_ref, data_compra, categoria_id, cartao_id, valor, descricao,
          parcelado, total_parcelas, tipo_valor, revisar, revisar_motivo
        });
        
        // Meta Débito friendly warning
        if (res.alerta_meta_debito) {
          this.showCreditCardWarning(res.cartao_nome);
        } else {
          this.showToast('Lançamento salvo com sucesso!', 'success');
        }
      }

      this.toggleModal('modal-lancamento', false);
      await this.loadCurrentMonthData();
    } catch (err) {
      this.showToast(err.message || 'Erro ao salvar lançamento.', 'danger');
    }
  },

  showCreditCardWarning(cartaoNome) {
    const warningModal = document.getElementById('modal-credit-warning');
    if (warningModal) {
      document.getElementById('credit-warning-card-name').innerText = cartaoNome;
      const chk = document.getElementById('credit-warning-disable');
      if (chk) chk.checked = false;
      this.toggleModal('modal-credit-warning', true);
    } else {
      this.showToast(`Lançado no crédito (${cartaoNome}). Lembre da meta de viver no débito!`, 'warning');
    }
  },

  async toggleDebitoAlert(enabled) {
    try {
      await API.saveLembretesConfig({ alerta_meta_debito: enabled ? 1 : 0 });
      const cfgChk = document.getElementById('cfg-alerta-debito');
      if (cfgChk) cfgChk.checked = enabled;
      this.showToast(enabled ? 'Alerta "Viver no Débito" ativado!' : 'Alerta "Viver no Débito" desativado.', 'success');
    } catch (err) {
      this.showToast('Erro ao atualizar preferência do alerta.', 'danger');
    }
  },

  findLancamentoById(id) {
    const data = this.state.monthData;
    if (!data || !data.por_categoria) return null;
    for (const group of data.por_categoria) {
      const found = (group.itens || []).find(i => i.id === id);
      if (found) return found;
    }
    return null;
  },

  deleteLancamento(id) {
    const item = this.findLancamentoById(id);
    if (!item) {
      this.showToast('Lançamento não encontrado na lista atual. Recarregando...', 'warning');
      this.loadCurrentMonthData();
      return;
    }

    this.state.deletingLancamentoId = id;
    const summaryEl = document.getElementById('delete-lanc-summary');
    const parcelaInfoEl = document.getElementById('delete-lanc-parcela-info');
    const errEl = document.getElementById('delete-lanc-error');
    const btnSingle = document.getElementById('btn-delete-lanc-single');
    const btnGrupo = document.getElementById('btn-delete-lanc-grupo');
    const btnConfirm = document.getElementById('btn-delete-lanc-confirm');

    if (errEl) {
      errEl.style.display = 'none';
      errEl.textContent = '';
    }

    const desc = item.descricao ? this.escapeHtml(item.descricao) : '<em>(Sem descrição)</em>';
    const dataTxt = item.data_compra ? this.formatDate(item.data_compra) : 'Sem data';
    const valorTxt = this.formatMoney(item.valor);
    const formaTxt = this.escapeHtml(item.cartao_nome || '-');
    const revisarBadge = item.revisar ? ' <span class="badge badge-revisar">⚠️ Revisar</span>' : '';

    if (summaryEl) {
      summaryEl.innerHTML = `
        <div><strong>Descrição:</strong> ${desc}${revisarBadge}</div>
        <div><strong>Valor:</strong> ${valorTxt}</div>
        <div><strong>Data:</strong> ${dataTxt}</div>
        <div><strong>Forma:</strong> ${formaTxt}</div>
      `;
    }

    const grupoCount = Number(item.grupo_parcelas_count || 1);
    const isGrupoParcelado = Boolean(item.parcelado && item.grupo_parcela_id && grupoCount > 1);

    if (isGrupoParcelado) {
      if (parcelaInfoEl) {
        parcelaInfoEl.style.display = 'block';
        parcelaInfoEl.innerHTML = `📦 <strong>Compra parcelada (${item.parcela_atual}ª de ${item.total_parcelas}):</strong> existem <strong>${grupoCount} parcela(s)</strong> neste grupo. Escolha se deseja apagar apenas esta parcela ou todas as ${grupoCount} parcelas.`;
      }
      if (btnSingle) {
        btnSingle.style.display = 'inline-flex';
        btnSingle.disabled = false;
      }
      if (btnGrupo) {
        btnGrupo.style.display = 'inline-flex';
        btnGrupo.disabled = false;
        btnGrupo.textContent = `🗑️ Apagar todas (${grupoCount} parcelas do grupo)`;
      }
      if (btnConfirm) btnConfirm.style.display = 'none';
    } else {
      if (parcelaInfoEl) parcelaInfoEl.style.display = 'none';
      if (btnSingle) btnSingle.style.display = 'none';
      if (btnGrupo) btnGrupo.style.display = 'none';
      if (btnConfirm) {
        btnConfirm.style.display = 'inline-flex';
        btnConfirm.disabled = false;
      }
    }

    this.toggleModal('modal-confirm-delete-lancamento', true);
  },

  closeDeleteLancamentoModal() {
    this.state.deletingLancamentoId = null;
    this.toggleModal('modal-confirm-delete-lancamento', false);
  },

  async confirmDeleteLancamento(escopo = 'single') {
    const id = this.state.deletingLancamentoId;
    if (!id) return;

    const errEl = document.getElementById('delete-lanc-error');
    const btns = [
      document.getElementById('btn-delete-lanc-single'),
      document.getElementById('btn-delete-lanc-grupo'),
      document.getElementById('btn-delete-lanc-confirm')
    ].filter(Boolean);

    btns.forEach(b => { b.disabled = true; });
    if (errEl) {
      errEl.style.display = 'none';
      errEl.textContent = '';
    }

    try {
      const res = await API.deleteLancamento(id, escopo);
      this.closeDeleteLancamentoModal();
      this.showToast((res && res.message) || 'Lançamento excluído!', 'success');
      this._lastStats = null;
      this._lastCurStats = null;
      await this.loadCurrentMonthData();
      if (this.state.currentTab === 'estatisticas') {
        await this.renderEstatisticas();
      } else if (this.state.currentTab === 'metas') {
        await this.renderMetas();
      }
    } catch (err) {
      const msg = (err && err.message) ? err.message : 'Erro ao excluir lançamento.';
      if (errEl) {
        errEl.textContent = `Erro ao apagar: ${msg}`;
        errEl.style.display = 'block';
      }
      this.showToast(`Erro ao excluir: ${msg}`, 'danger');
      btns.forEach(b => { b.disabled = false; });
    }
  },

  openNewMesModal() {
    // Suggest next month
    const [ano, mes] = this.state.currentMonth.split('-').map(Number);
    let nextMes = mes + 1;
    let nextAno = ano;
    if (nextMes > 12) {
      nextMes = 1;
      nextAno++;
    }
    const defaultNext = `${nextAno}-${String(nextMes).padStart(2, '0')}`;
    document.getElementById('novo-mes-ref').value = defaultNext;
    document.getElementById('novo-mes-renda').value = '';
    document.getElementById('novo-mes-limite').value = '';
    this.toggleModal('modal-novo-mes', true);
  },

  async saveNovoMes() {
    const mesRef = document.getElementById('novo-mes-ref').value;
    const renda = parseFloat(document.getElementById('novo-mes-renda').value) || 0.0;
    const limite = parseFloat(document.getElementById('novo-mes-limite').value) || 0.0;

    if (!mesRef) return;
    try {
      await API.iniciarNovoMes(mesRef, renda, limite);
      this.toggleModal('modal-novo-mes', false);
      this.showToast(`Mês ${mesRef} iniciado!`, 'success');
      await this.loadInitialData();
      await this.changeMonth(mesRef);
    } catch (err) {
      this.showToast(err.message || 'Erro ao criar mês.', 'danger');
    }
  },

  // Rendas Extras
  openNewRendaModal() {
    document.getElementById('renda-mes-ref').value = this.state.currentMonth;
    document.getElementById('renda-data').value = new Date().toISOString().slice(0, 10);
    document.getElementById('renda-origem').value = '';
    document.getElementById('renda-valor').value = '';
    document.getElementById('renda-descricao').value = '';
    this.toggleModal('modal-renda-extra', true);
  },

  async saveRendaExtra() {
    const mes_ref = document.getElementById('renda-mes-ref').value;
    const data = document.getElementById('renda-data').value;
    const origem = document.getElementById('renda-origem').value.trim();
    const valor = parseFloat(document.getElementById('renda-valor').value);
    const descricao = document.getElementById('renda-descricao').value.trim();

    if (!origem || isNaN(valor) || valor <= 0) {
      this.showToast('Informe a origem e o valor da renda.', 'danger');
      return;
    }

    try {
      await API.createRendaExtra({ mes_ref, data, origem, valor, descricao });
      this.showToast('Renda extra registrada!', 'success');
      this.toggleModal('modal-renda-extra', false);
      await this.loadCurrentMonthData();
    } catch (err) {
      this.showToast(err.message || 'Erro ao registrar renda.', 'danger');
    }
  },

  async deleteRendaExtra(id) {
    if (!confirm('Deseja excluir esta renda extra?')) return;
    try {
      await API.deleteRendaExtra(id);
      this.showToast('Renda extra excluída!', 'success');
      await this.loadCurrentMonthData();
    } catch (err) {
      this.showToast('Erro ao excluir.', 'danger');
    }
  },

  // Contas Fixas
  async toggleContaFixa(id) {
    try {
      await API.toggleContaFixa(id, this.state.currentMonth);
      await this.loadCurrentMonthData();
    } catch (err) {
      this.showToast('Erro ao alternar status da conta fixa.', 'danger');
    }
  },

  openNewContaFixaModal() {
    document.getElementById('cf-nome').value = '';
    document.getElementById('cf-valor').value = '';
    document.getElementById('cf-dia').value = '10';
    const diasEl = document.getElementById('cf-dias-aviso');
    if (diasEl) diasEl.value = '3,0';
    this.toggleModal('modal-conta-fixa', true);
  },

  async saveContaFixa() {
    const nome = document.getElementById('cf-nome').value.trim();
    const valor = parseFloat(document.getElementById('cf-valor').value);
    const dia_vencimento = parseInt(document.getElementById('cf-dia').value, 10);
    const dias_aviso = (document.getElementById('cf-dias-aviso')?.value || '3,0').trim();

    if (!nome || isNaN(valor) || valor <= 0 || isNaN(dia_vencimento)) {
      this.showToast('Preencha os dados da conta fixa.', 'danger');
      return;
    }

    try {
      await API.createContaFixa({ nome, valor, dia_vencimento, dias_aviso });
      this.showToast('Conta fixa adicionada!', 'success');
      this.toggleModal('modal-conta-fixa', false);
      await this.loadCurrentMonthData();
    } catch (err) {
      this.showToast(err.message || 'Erro ao salvar conta fixa.', 'danger');
    }
  },

  // Dívidas
  openNewDividaModal() {
    document.getElementById('div-credor').value = '';
    document.getElementById('div-total').value = '';
    document.getElementById('div-pago').value = '0.00';
    document.getElementById('div-desc').value = '';
    this.toggleModal('modal-divida', true);
  },

  async saveDivida() {
    const credor = document.getElementById('div-credor').value.trim();
    const valor_total = parseFloat(document.getElementById('div-total').value);
    const valor_pago = parseFloat(document.getElementById('div-pago').value) || 0.0;
    const descricao = document.getElementById('div-desc').value.trim();

    if (!credor || isNaN(valor_total) || valor_total <= 0) {
      this.showToast('Preencha o credor e o valor total.', 'danger');
      return;
    }

    try {
      await API.createDivida({ credor, valor_total, valor_pago, descricao });
      this.showToast('Dívida cadastrada!', 'success');
      this.toggleModal('modal-divida', false);
      await this.renderMetas();
    } catch (err) {
      this.showToast(err.message || 'Erro ao cadastrar dívida.', 'danger');
    }
  },

  openPagarDividaModalById(id) {
    const d = (this.state.dividasList || []).find(item => item.id === id);
    if (!d) return;
    this.openPagarDividaModal(d.id, d.credor, d.saldo_devedor);
  },

  openPagarDividaModal(id, credor, saldo) {
    document.getElementById('pag-divida-id').value = id;
    document.getElementById('pag-divida-credor').innerText = credor;
    document.getElementById('pag-divida-saldo').innerText = this.formatMoney(saldo);
    document.getElementById('pag-divida-valor').value = '';
    document.getElementById('pag-divida-obs').value = '';
    this.toggleModal('modal-pagar-divida', true);
  },

  async savePagamentoDivida() {
    const id = parseInt(document.getElementById('pag-divida-id').value, 10);
    const valor = parseFloat(document.getElementById('pag-divida-valor').value);
    const observacao = document.getElementById('pag-divida-obs').value.trim();
    const mes_ref = this.state.currentMonth;

    if (isNaN(valor) || valor <= 0) {
      this.showToast('Informe um valor de pagamento válido.', 'danger');
      return;
    }

    try {
      await API.pagarDivida(id, { valor, observacao, mes_ref });
      this.showToast('Pagamento registrado!', 'success');
      this.toggleModal('modal-pagar-divida', false);
      await this.renderMetas();
    } catch (err) {
      this.showToast(err.message || 'Erro ao registrar pagamento.', 'danger');
    }
  },

  async deleteDivida(id) {
    if (!confirm('Deseja excluir esta dívida?')) return;
    try {
      await API.deleteDivida(id);
      this.showToast('Dívida excluída!', 'success');
      await this.renderMetas();
    } catch (err) {
      this.showToast('Erro ao excluir dívida.', 'danger');
    }
  },

  // Reserva
  openReservaMovModal() {
    document.getElementById('res-tipo').value = 'deposito';
    document.getElementById('res-valor').value = '';
    document.getElementById('res-desc').value = '';
    this.toggleModal('modal-reserva-mov', true);
  },

  async saveReservaMov() {
    const tipo = document.getElementById('res-tipo').value;
    const valor = parseFloat(document.getElementById('res-valor').value);
    const descricao = document.getElementById('res-desc').value.trim();
    const mes_ref = this.state.currentMonth;

    if (isNaN(valor) || valor <= 0) {
      this.showToast('Informe um valor válido.', 'danger');
      return;
    }

    try {
      await API.movimentarReserva({ tipo, valor, descricao, mes_ref });
      this.showToast('Movimentação da reserva registrada!', 'success');
      this.toggleModal('modal-reserva-mov', false);
      await this.loadCurrentMonthData();
      await this.renderMetas();
    } catch (err) {
      this.showToast(err.message || 'Erro ao movimentar reserva.', 'danger');
    }
  },

  // Nova Categoria Modal
  openNewCategoryModal() {
    document.getElementById('cat-nome-novo').value = '';
    document.getElementById('cat-cor-novo').value = '#4f46e5';
    document.getElementById('cat-desc-livre').checked = false;
    this.toggleModal('modal-nova-categoria', true);
  },

  async saveNovaCategoria() {
    const nome = document.getElementById('cat-nome-novo').value.trim();
    const cor = document.getElementById('cat-cor-novo').value;
    const descricao_livre = document.getElementById('cat-desc-livre').checked ? 1 : 0;

    if (!nome) {
      this.showToast('Informe o nome da categoria.', 'danger');
      return;
    }

    try {
      await API.createCategoria({ nome, cor, descricao_livre });
      this.showToast('Categoria criada!', 'success');
      this.toggleModal('modal-nova-categoria', false);
      await this.loadInitialData();
    } catch (err) {
      this.showToast(err.message || 'Erro ao criar categoria.', 'danger');
    }
  },

  // Due Bill popup alert
  showDueBillModal(alertas) {
    const container = document.getElementById('due-bill-items');
    if (!container) return;

    container.innerHTML = alertas.map(a => {
      const isFatura = a.tipo === 'fatura_credito';
      const bg = isFatura ? 'var(--warning-bg)' : 'var(--expense-bg)';
      const border = isFatura ? 'var(--warning)' : 'var(--expense)';
      const titleColor = isFatura ? 'var(--warning)' : 'var(--expense)';
      const msgColor = 'var(--text-primary)';
      const icon = isFatura ? '💳 ' : '📄 ';
      return `
        <div style="background: ${bg}; border: 1px solid ${border}; border-radius: var(--radius-sm); padding: 12px; margin-bottom: 8px;">
          <div style="font-weight: 700; color: ${titleColor};">${icon}${this.escapeHtml(a.nome)} - ${this.formatMoney(a.valor)}</div>
          <div style="font-size: 13px; color: ${msgColor};">${this.escapeHtml(a.mensagem)}</div>
        </div>
      `;
    }).join('');

    this.toggleModal('modal-due-bills', true);
  },

  // Settings & Reminders
  async saveEmailConfig() {
    const admin_email = document.getElementById('cfg-email').value.trim();
    const email_provider = document.getElementById('cfg-email-provider').value;
    const smtp_host = document.getElementById('cfg-smtp-host').value.trim();
    const smtp_port = document.getElementById('cfg-smtp-port').value.trim();
    const smtp_user = document.getElementById('cfg-smtp-user').value.trim();
    const smtp_pass = document.getElementById('cfg-smtp-pass').value;
    const smtp_ssl = document.getElementById('cfg-smtp-ssl').checked ? '1' : '0';
    const resend_api_key = document.getElementById('cfg-resend-key').value.trim();
    const dias_aviso_vencimento = document.getElementById('cfg-dias-aviso').value.trim();

    try {
      await API.saveLembretesConfig({
        admin_email, email_provider, smtp_host, smtp_port, smtp_user, smtp_pass, smtp_ssl,
        resend_api_key, dias_aviso_vencimento
      });
      const me = await API.getMe();
      this.updateEmailStatusUI(!!me.email_configured, me.last_email_test_at || '');
      this.showToast('Configurações salvas com sucesso!', 'success');
    } catch (err) {
      this.showToast('Erro ao salvar configurações.', 'danger');
    }
  },

  async saveCartaoFechamento(cartaoId, dia) {
    try {
      const diaNum = parseInt(dia) || 1;
      await API.updateCartao(cartaoId, { dia_fechamento: diaNum });
      const card = this.state.cards.find(c => c.id === cartaoId);
      if (card) card.dia_fechamento = diaNum;
      this.showToast('Dia de fechamento atualizado!', 'success');
    } catch (e) {
      this.showToast('Erro ao atualizar fechamento.', 'danger');
    }
  },

  async testEmailAlert() {
    const email = document.getElementById('cfg-email').value.trim();
    const feedbackEl = document.getElementById('email-test-feedback');
    if (feedbackEl) {
      feedbackEl.style.display = 'none';
      feedbackEl.textContent = '';
    }
    if (!email) {
      this.showToast('Informe um e-mail de destino primeiro.', 'danger');
      return;
    }
    this.showToast('Enviando e-mail de teste...', 'warning');
    try {
      const res = await API.testEmail(email);
      const okMsg = res.message || 'E-mail de teste enviado com sucesso!';
      this.showToast(okMsg, 'success');
      if (feedbackEl) {
        feedbackEl.style.display = 'block';
        feedbackEl.style.background = 'var(--income-bg)';
        feedbackEl.style.border = '1px solid var(--income)';
        feedbackEl.style.color = 'var(--income)';
        feedbackEl.textContent = okMsg;
      }
      if (res.last_email_test_at) {
        this.updateEmailStatusUI(true, res.last_email_test_at);
      }
    } catch (err) {
      const errMsg = err.message || 'Erro ao enviar e-mail de teste.';
      this.showToast(errMsg, 'danger');
      if (feedbackEl) {
        feedbackEl.style.display = 'block';
        feedbackEl.style.background = 'var(--expense-bg)';
        feedbackEl.style.border = '1px solid var(--expense)';
        feedbackEl.style.color = 'var(--expense)';
        feedbackEl.textContent = errMsg;
      }
    }
  },

  async changePassword() {
    const old_password = document.getElementById('pwd-old').value;
    const new_password = document.getElementById('pwd-new').value;
    const email = document.getElementById('pwd-email').value.trim();

    if (!old_password || !new_password) {
      this.showToast('Informe a senha atual e a nova senha.', 'danger');
      return;
    }

    try {
      await API.changePassword(old_password, new_password, email);
      this.showToast('Senha alterada com sucesso!', 'success');
      document.getElementById('pwd-old').value = '';
      document.getElementById('pwd-new').value = '';
    } catch (err) {
      this.showToast(err.message || 'Erro ao alterar senha.', 'danger');
    }
  },

  async downloadCSV() {
    try {
      const blob = await API.request('/api/export/csv');
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `minhas_financas_${new Date().toISOString().slice(0, 10)}.csv`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      this.showToast('Planilha CSV baixada!', 'success');
    } catch (err) {
      this.showToast('Erro ao exportar CSV.', 'danger');
    }
  },

  triggerBlobDownload(blob, fileName, mimeType) {
    if (window.AndroidDownloadBridge && typeof window.AndroidDownloadBridge.saveBase64File === 'function') {
      const reader = new FileReader();
      reader.onloadend = () => {
        window.AndroidDownloadBridge.saveBase64File(reader.result, fileName, mimeType);
      };
      reader.readAsDataURL(blob);
      return;
    }
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = fileName;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(url);
  },

  async downloadBackup() {
    try {
      const backup = await API.getBackup();
      const str = JSON.stringify(backup, null, 2);
      const blob = new Blob([str], { type: 'application/json' });
      const fileName = `minhas_financas_backup_${new Date().toISOString().slice(0, 10)}.json`;
      this.triggerBlobDownload(blob, fileName, 'application/json');
      this.showToast('Backup JSON baixado!', 'success');
    } catch (err) {
      this.showToast('Erro ao gerar backup.', 'danger');
    }
  },

  async downloadDatabase() {
    try {
      const token = API.getToken();
      const resp = await fetch('/api/backup/db', {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (!resp.ok) throw new Error('Falha ao exportar banco.');
      const blob = await resp.blob();
      const fileName = `financas_backup_${new Date().toISOString().slice(0, 10)}.db`;
      this.triggerBlobDownload(blob, fileName, 'application/x-sqlite3');
      this.showToast('Download do banco SQLite (.db) concluído!', 'success');
    } catch (err) {
      this.showToast(err.message || 'Erro ao baixar arquivo do banco.', 'danger');
    }
  },

  // Exportações Mensais (PDF e XLSX)
  async downloadMesPDF() {
    const mes = this.state.currentMonth;
    if (!mes) return;
    this.showToast('Gerando PDF do mês...', 'warning');
    try {
      const token = API.getToken();
      const resp = await fetch(`/api/mes/pdf?mes_ref=${mes}`, {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (!resp.ok) throw new Error('Falha ao gerar PDF.');
      const blob = await resp.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `relatorio_mes_${mes}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      this.showToast('PDF do mês baixado com sucesso!', 'success');
    } catch (e) {
      this.showToast('Erro ao baixar PDF do mês.', 'danger');
    }
  },

  async downloadMesXLSX() {
    const mes = this.state.currentMonth;
    if (!mes) return;
    this.showToast('Gerando planilha XLSX do mês...', 'warning');
    try {
      const token = API.getToken();
      const resp = await fetch(`/api/mes/xlsx?mes_ref=${mes}`, {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (!resp.ok) throw new Error('Falha ao gerar XLSX.');
      const blob = await resp.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `planilha_mes_${mes}.xlsx`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      this.showToast('Planilha XLSX baixada com sucesso!', 'success');
    } catch (e) {
      this.showToast('Erro ao baixar planilha XLSX.', 'danger');
    }
  },

  // Modal Fatura (PDF e WhatsApp)
  async openFaturaModal() {
    if (!this.state.cards || this.state.cards.length === 0) {
      this.state.cards = await API.getCartoes();
    }
    const select = document.getElementById('fatura-cartao-id');
    if (select) {
      const creditCards = this.state.cards.filter(c => c.ativo !== 0 && c.tipo === 'credito');
      const list = creditCards.length > 0 ? creditCards : this.state.cards.filter(c => c.ativo !== 0);
      select.innerHTML = list.map(c => `
        <option value="${c.id}">${this.escapeHtml(c.nome)} (${this.escapeHtml(this.formatTipoForma(c.tipo))})</option>
      `).join('');
      const defaultCard = list[0] || null;
      if (defaultCard) select.value = defaultCard.id;
    }

    document.getElementById('fatura-mes-ref').value = this.state.currentMonth;
    document.getElementById('fatura-tipo-periodo').value = 'mes';
    this.onFaturaTipoPeriodoChange();
    this.toggleModal('modal-fatura-card', true);
  },

  onFaturaCartaoChange() {
    this.updateCicloPreview();
  },

  onFaturaTipoPeriodoChange() {
    const tipo = document.getElementById('fatura-tipo-periodo').value;
    document.getElementById('fatura-opt-mes').style.display = tipo === 'mes' ? 'block' : 'none';
    document.getElementById('fatura-opt-ciclo').style.display = tipo === 'ciclo' ? 'block' : 'none';
    document.getElementById('fatura-opt-datas').style.display = tipo === 'datas' ? 'flex' : 'none';
    if (tipo === 'ciclo') {
      this.updateCicloPreview();
    }
  },

  updateCicloPreview() {
    const cardId = parseInt(document.getElementById('fatura-cartao-id').value);
    const card = (this.state.cards || []).find(c => c.id === cardId);
    const diaFechamento = (card && card.dia_fechamento) ? card.dia_fechamento : 1;

    const [anoStr, mesStr] = (this.state.currentMonth || '2026-11').split('-');
    const ano = parseInt(anoStr);
    const mes = parseInt(mesStr);

    // Ciclo: do dia de fechamento do mês anterior até o dia anterior de fechamento do mês atual
    // Ou dia Fechamento do mês N-1 a Fechamento - 1 do mês N
    let prevMes = mes - 1;
    let prevAno = ano;
    if (prevMes === 0) { prevMes = 12; prevAno = ano - 1; }

    const dIniStr = `${prevAno}-${String(prevMes).padStart(2, '0')}-${String(diaFechamento).padStart(2, '0')}`;
    
    // Dia anterior ao fechamento no mês atual
    const dtFim = new Date(ano, mes - 1, diaFechamento);
    dtFim.setDate(dtFim.getDate() - 1);
    const dFimStr = dtFim.toISOString().slice(0, 10);

    const descEl = document.getElementById('fatura-ciclo-desc');
    const hintEl = document.getElementById('fatura-ciclo-hint');
    if (descEl) descEl.value = `${dIniStr.split('-').reverse().join('/')} a ${dFimStr.split('-').reverse().join('/')}`;
    if (hintEl) hintEl.innerText = `Fechamento no dia ${diaFechamento} (configurável em Ajustes).`;

    // Armazenar temporariamente no elemento para download
    descEl.dataset.dataIni = dIniStr;
    descEl.dataset.dataFim = dFimStr;
  },

  getFaturaParams() {
    const cardId = document.getElementById('fatura-cartao-id').value;
    const tipo = document.getElementById('fatura-tipo-periodo').value;
    const params = { cartao_id: cardId };

    if (tipo === 'mes') {
      params.mes_ref = this.state.currentMonth;
    } else if (tipo === 'ciclo') {
      const descEl = document.getElementById('fatura-ciclo-desc');
      params.data_ini = descEl.dataset.dataIni;
      params.data_fim = descEl.dataset.dataFim;
      params.periodo_label = `Ciclo de Fatura (${descEl.value})`;
    } else if (tipo === 'datas') {
      params.data_ini = document.getElementById('fatura-data-ini').value;
      params.data_fim = document.getElementById('fatura-data-fim').value;
      if (!params.data_ini || !params.data_fim) {
        this.showToast('Preencha data inicial e data final.', 'danger');
        return null;
      }
    }
    return params;
  },

  async downloadFaturaPDF() {
    const params = this.getFaturaParams();
    if (!params) return;

    this.showToast('Gerando fatura em PDF...', 'warning');
    try {
      const qs = new URLSearchParams(params).toString();
      const token = API.getToken();
      const resp = await fetch(`/api/fatura/pdf?${qs}`, {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (!resp.ok) throw new Error('Falha ao gerar fatura.');
      const blob = await resp.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `fatura_cartao_${params.cartao_id}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      this.showToast('Fatura em PDF baixada com sucesso!', 'success');
      this.toggleModal('modal-fatura-card', false);
    } catch (e) {
      this.showToast('Erro ao baixar fatura em PDF.', 'danger');
    }
  },

  async copyFaturaWhatsApp() {
    const params = this.getFaturaParams();
    if (!params) return;

    try {
      const res = await API.getFaturaWhatsApp(params);
      if (res && res.texto) {
        await navigator.clipboard.writeText(res.texto);
        this.showToast('Resumo copiado para a área de transferência! Cole no WhatsApp.', 'success');
      } else {
        throw new Error('Texto vazio.');
      }
    } catch (e) {
      this.showToast('Erro ao gerar resumo para WhatsApp.', 'danger');
    }
  },

  renderQuickEntrySelects() {
    const catSelect = document.getElementById('rapido-categoria');
    const crdSelect = document.getElementById('rapido-cartao');
    if (catSelect && this.state.categories && this.state.categories.length > 0) {
      const curCat = catSelect.value;
      catSelect.innerHTML = this.state.categories.map(c => 
        `<option value="${c.id}">${this.escapeHtml(c.nome)}</option>`
      ).join('');
      if (curCat) catSelect.value = curCat;
    }
    if (crdSelect && this.state.cards && this.state.cards.length > 0) {
      const curCrd = crdSelect.value;
      const activeCards = this.state.cards.filter(c => c.ativo !== 0);
      crdSelect.innerHTML = activeCards.map(crt => 
        `<option value="${crt.id}">${this.escapeHtml(crt.nome)} (${this.escapeHtml(this.formatTipoForma(crt.tipo))})</option>`
      ).join('');
      if (curCrd && activeCards.some(c => String(c.id) === String(curCrd))) {
        crdSelect.value = curCrd;
      }
      this.onRapidoCartaoChange();
    }
  },

  onRapidoCartaoChange() {
    const box = document.getElementById('rapido-parcelas-box');
    const crdSelect = document.getElementById('rapido-cartao');
    if (!box || !crdSelect) return;
    const cardId = parseInt(crdSelect.value, 10);
    const card = (this.state.cards || []).find(c => c.id === cardId);
    const isCredito = card && card.tipo === 'credito';
    box.style.display = isCredito ? 'block' : 'none';
    if (!isCredito) {
      const chk = document.getElementById('rapido-parcelado');
      if (chk) chk.checked = false;
      const opts = document.getElementById('rapido-parcelas-options');
      if (opts) opts.style.display = 'none';
    }
  },

  onRapidoParceladoChange() {
    const chk = document.getElementById('rapido-parcelado');
    const opts = document.getElementById('rapido-parcelas-options');
    if (chk && opts) {
      opts.style.display = chk.checked ? 'block' : 'none';
    }
  },

  async saveLancamentoRapido() {
    const valorInput = document.getElementById('rapido-valor');
    const catSelect = document.getElementById('rapido-categoria');
    const crdSelect = document.getElementById('rapido-cartao');
    const descInput = document.getElementById('rapido-descricao');
    const btnSave = document.getElementById('btn-save-rapido');

    const valor = parseFloat(valorInput.value);
    if (!valor || valor <= 0) {
      this.showToast('Informe um valor válido maior que zero.', 'warning');
      valorInput.focus();
      return;
    }

    const categoriaId = parseInt(catSelect.value, 10);
    const cartaoId = parseInt(crdSelect.value, 10);
    const descricao = (descInput.value || '').trim();

    // Data de hoje e mês atual
    const today = new Date();
    const yyyy = today.getFullYear();
    const mm = String(today.getMonth() + 1).padStart(2, '0');
    const dd = String(today.getDate()).padStart(2, '0');
    const dataCompra = `${yyyy}-${mm}-${dd}`;
    const mesRef = this.state.currentMonth || `${yyyy}-${mm}`;

    btnSave.disabled = true;
    btnSave.innerHTML = '<span>⏳ Salvando...</span>';

    const cardObj = (this.state.cards || []).find(c => c.id === cartaoId);
    const isCredito = cardObj && cardObj.tipo === 'credito';
    const parceladoChk = document.getElementById('rapido-parcelado');
    const isParcelado = isCredito && parceladoChk && parceladoChk.checked;
    const totalParcelas = isParcelado ? (parseInt(document.getElementById('rapido-num-parcelas').value, 10) || 2) : 1;
    const tipoValor = isParcelado ? (document.getElementById('rapido-tipo-valor').value || 'total') : 'parcela';

    try {
      const payload = {
        mes_ref: mesRef,
        data_compra: dataCompra,
        categoria_id: categoriaId,
        cartao_id: cartaoId,
        valor: valor,
        descricao: descricao,
        parcelado: isParcelado ? 1 : 0,
        total_parcelas: totalParcelas,
        tipo_valor: tipoValor
      };

      const res = await API.createLancamento(payload);
      if (res && res.success) {
        const catObj = this.state.categories.find(c => c.id === categoriaId);
        const crdObj = this.state.cards.find(c => c.id === cartaoId);
        
        if (res.alerta_meta_debito) {
          this.showCreditCardWarning(res.cartao_nome || (crdObj ? crdObj.nome : 'Crédito'));
        } else {
          this.showToast(`✓ Salvo: R$ ${valor.toFixed(2).replace('.', ',')} (${catObj ? catObj.nome : ''})`, 'success');
        }
        
        // Histórico recente
        this.state.recentQuickEntries.unshift({
          valor: valor,
          categoria: catObj ? catObj.nome : '',
          cartao: crdObj ? crdObj.nome : '',
          descricao: descricao,
          hora: new Date().toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })
        });
        this.renderQuickRecentList();

        // Limpar inputs e voltar foco
        valorInput.value = '';
        descInput.value = '';
        if (parceladoChk) parceladoChk.checked = false;
        const rOpts = document.getElementById('rapido-parcelas-options');
        if (rOpts) rOpts.style.display = 'none';
        valorInput.focus();

        // Atualizar dados do mês em background
        this.loadCurrentMonthData();
      } else {
        this.showToast(res.error || 'Erro ao salvar lançamento.', 'danger');
      }
    } catch (err) {
      this.showToast(err.message || 'Erro ao salvar lançamento.', 'danger');
    } finally {
      btnSave.disabled = false;
      btnSave.innerHTML = '<span>💾 SALVAR LANÇAMENTO</span>';
    }
  },

  renderQuickRecentList() {
    const listEl = document.getElementById('quick-recent-list');
    if (!listEl) return;
    if (!this.state.recentQuickEntries || this.state.recentQuickEntries.length === 0) {
      listEl.innerHTML = '<div class="quick-empty-hint">Nenhum lançamento adicionado nesta sessão ainda.</div>';
      return;
    }
    listEl.innerHTML = this.state.recentQuickEntries.slice(0, 5).map(item => `
      <div class="quick-recent-item">
        <div>
          <div class="quick-recent-desc">
            <span>${this.escapeHtml(item.descricao || item.categoria)}</span>
            <span class="quick-recent-badge">${this.escapeHtml(item.cartao)}</span>
            <span style="font-size: 11px; color: var(--text-muted);">${this.escapeHtml(item.hora)}</span>
          </div>
        </div>
        <div class="quick-recent-val">- ${this.formatMoney(item.valor)}</div>
      </div>
    `).join('');
  },

  async handleRestoreFile(event) {
    const file = event.target.files[0];
    if (!file) return;

    if (!confirm('Atenção: A restauração substituirá os dados atuais pelo backup selecionado. Deseja continuar?')) {
      event.target.value = '';
      return;
    }

    const reader = new FileReader();
    reader.onload = async (e) => {
      try {
        const json = JSON.parse(e.target.result);
        await API.restoreBackup(json);
        this.showToast('Backup restaurado com sucesso!', 'success');
        if (window.Mercado) {
          Mercado.state.currentCompra = null;
        }
        await this.loadInitialData();
        if (this.state.currentTab === 'mercado' && window.Mercado) {
          await Mercado.openTab();
        }
      } catch (err) {
        this.showToast('Arquivo de backup inválido.', 'danger');
      }
    };
    reader.readAsText(file);
    event.target.value = '';
  },

  // Auth Modal
  showLoginModal(show) {
    this.toggleModal('modal-login', show);
    if (show) {
      const emailInput = document.getElementById('login-email');
      const passInput = document.getElementById('login-password');
      const savedEmail = localStorage.getItem('mf_last_email') || '';
      if (emailInput && !emailInput.value) {
        emailInput.value = savedEmail;
      }
      setTimeout(() => {
        if (passInput) passInput.focus();
      }, 100);
    }
  },

  async doLogin() {
    const emailInput = document.getElementById('login-email');
    const passInput = document.getElementById('login-password');
    const lockoutBox = document.getElementById('login-lockout-box');
    const btnSubmit = document.getElementById('btn-login-submit');

    const email = (emailInput.value || '').trim();
    const pass = passInput.value;
    if (!email || !pass) {
      this.showToast('Preencha seu e-mail e senha.', 'warning');
      return;
    }

    if (lockoutBox) lockoutBox.style.display = 'none';
    if (btnSubmit) {
      btnSubmit.disabled = true;
      btnSubmit.innerText = 'Entrando...';
    }

    try {
      const res = await API.login(email, pass);
      API.setToken(res.token);
      localStorage.setItem('mf_last_email', email);
      this.showLoginModal(false);
      this.showToast('Acesso autorizado com sucesso!', 'success');
      await this.loadInitialData();
      await this.checkDueBillAlerts();
      if (window.innerWidth <= 768) {
        this.switchTab('rapido');
      }
    } catch (err) {
      if (lockoutBox) {
        lockoutBox.innerText = err.message || 'Falha ao autenticar.';
        lockoutBox.style.display = 'block';
      }
      this.showToast(err.message || 'E-mail ou senha incorretos.', 'danger');
    } finally {
      if (btnSubmit) {
        btnSubmit.disabled = false;
        btnSubmit.innerText = 'Entrar no App';
      }
    }
  },

  async doLogout() {
    try {
      await API.logout();
    } catch (e) {}
    API.clearToken();
    window.location.reload();
  },

  // UI Utilities
  toggleModal(modalId, show) {
    const modal = document.getElementById(modalId);
    if (modal) {
      if (!show && document.activeElement && modal.contains(document.activeElement)) {
        document.activeElement.blur();
      }
      modal.classList.toggle('active', show);
    }
  },

  showToast(message, type = 'info') {
    const container = document.getElementById('toast-container');
    if (!container) return;

    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    const span = document.createElement('span');
    span.textContent = message;
    toast.appendChild(span);
    container.appendChild(toast);

    setTimeout(() => {
      toast.style.opacity = '0';
      toast.style.transform = 'translateX(20px)';
      toast.style.transition = 'all 0.3s ease';
      setTimeout(() => toast.remove(), 300);
    }, 3500);
  },

  bindEvents() {
    // Checkbox parcelas toggle
    const parcCheck = document.getElementById('lanc-parcelado');
    if (parcCheck) {
      parcCheck.addEventListener('change', (e) => {
        document.getElementById('parcelas-options').style.display = e.target.checked ? 'block' : 'none';
      });
    }

    // Provider select toggle
    const provSelect = document.getElementById('cfg-email-provider');
    if (provSelect) {
      provSelect.addEventListener('change', (e) => {
        const isResend = e.target.value === 'resend';
        document.getElementById('smtp-config-fields').style.display = isResend ? 'none' : 'block';
        document.getElementById('resend-config-fields').style.display = isResend ? 'block' : 'none';
      });
    }
  }
};

// Handler do botão Voltar do Android WebView
window.__handleAndroidBack = function () {
  const openModals = Array.from(document.querySelectorAll('.modal-overlay.active'))
    .filter((m) => m.id !== 'modal-login' && m.id !== 'modal-setup');
  if (openModals.length > 0) {
    const topModal = openModals[openModals.length - 1];
    App.toggleModal(topModal.id, false);
    return true;
  }

  if (window.App && App.state.currentTab === 'mercado' && window.Mercado) {
    if (Mercado.state.subview && Mercado.state.subview !== 'home') {
      Mercado.switchView('home');
      if (typeof Mercado.loadComprasLists === 'function') {
        Mercado.loadComprasLists().then(() => Mercado.renderHome());
      }
      return true;
    }
  }

  return false;
};

// Start app on DOM ready
document.addEventListener('DOMContentLoaded', () => {
  App.init();
});
