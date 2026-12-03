/**
 * Módulo de UI da Aba Mercado (Mobile-first, independente dos cartões do topo).
 */
window.Mercado = {
  state: {
    subview: 'home', // 'home' | 'carrinho' | 'lista' | 'config'
    mercados: [],
    categoriasItem: [],
    rascunhos: [],
    finalizadas: [],
    currentCompra: null,      // { compra, itens, pagamentos, lancamentos_vinculados, comparacao_mercados }
    editedItens: null,        // usado quando editando compra finalizada antes de salvar
    editingItemId: null,
    deletingCompra: null,
    usarListaCompraId: null,
    listaItens: [],           // [{ produto_id, nome, medida, unidade, quantidade }]
    pagamentosForm: [],       // [{ cartao_id, valor_str, parcelado, total_parcelas }]
    suggestTimer: null,
    listaSuggestTimer: null,
    isSubmitting: false
  },

  parseDecimal(val) {
    if (val === null || val === undefined) return NaN;
    const cleaned = String(val).trim().replace(',', '.');
    return parseFloat(cleaned);
  },

  toCentavos(val) {
    const num = typeof val === 'number' ? val : this.parseDecimal(val);
    if (isNaN(num)) return 0;
    return Math.round(num * 100);
  },

  formatDate(d) {
    return App.formatDate(d);
  },

  formatMoney(v) {
    return App.formatMoney(v);
  },

  async openTab() {
    await this.loadBaseData();
    await this.loadComprasLists();
    this.switchView(this.state.subview || 'home');
  },

  async loadBaseData() {
    try {
      const [mercados, catsItem] = await Promise.all([
        API.getMercados(false),
        API.getCategoriasItem()
      ]);
      this.state.mercados = mercados || [];
      this.state.categoriasItem = catsItem || [];
    } catch (err) {
      App.showToast(err.message || 'Erro ao carregar dados de mercado.', 'danger');
    }
  },

  async loadComprasLists() {
    try {
      const [rasc, fin] = await Promise.all([
        API.getComprasMercado('rascunho'),
        API.getComprasMercado('finalizada')
      ]);
      this.state.rascunhos = rasc || [];
      this.state.finalizadas = fin || [];
    } catch (err) {
      App.showToast(err.message || 'Erro ao listar compras.', 'danger');
    }
  },

  switchView(viewName) {
    this.state.subview = viewName;
    document.querySelectorAll('#mercado-subnav button').forEach(btn => {
      const active = btn.dataset.mview === viewName;
      btn.classList.toggle('btn-primary', active);
      btn.classList.toggle('btn-outline', !active);
    });
    document.querySelectorAll('.mercado-subview').forEach(el => {
      el.style.display = el.id === `mercado-sub-${viewName}` ? 'block' : 'none';
    });

    const btnCarrinho = document.getElementById('btn-mview-carrinho');
    if (btnCarrinho) {
      btnCarrinho.style.display = this.state.currentCompra ? 'inline-flex' : 'none';
    }

    if (viewName === 'home') {
      this.renderHome();
    } else if (viewName === 'carrinho') {
      this.renderCarrinho();
    } else if (viewName === 'lista') {
      this.renderLista();
    } else if (viewName === 'config') {
      this.renderConfig();
    }
  },

  // ==================== 1. INÍCIO ====================
  renderHome() {
    const rascEl = document.getElementById('mercado-rascunhos-list');
    const finEl = document.getElementById('mercado-finalizadas-list');

    if (rascEl) {
      if (this.state.rascunhos.length === 0) {
        rascEl.innerHTML = '<div style="color: var(--text-muted); font-size: 13px;">Nenhum rascunho em andamento.</div>';
      } else {
        rascEl.innerHTML = this.state.rascunhos.map(c => `
          <div class="mercado-list-row">
            <div>
              <div style="font-weight: 700;">${App.escapeHtml(c.mercado_nome)}</div>
              <div style="font-size: 12px; color: var(--text-muted);">
                ${this.formatDate(c.data_compra)} • ${c.itens_count} ite${c.itens_count === 1 ? 'm' : 'ns'}
              </div>
            </div>
            <div style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap;">
              <strong class="tabular-nums">${this.formatMoney(c.total)}</strong>
              <button type="button" class="btn btn-primary btn-sm" onclick="Mercado.openCompra(${c.id})">Continuar</button>
              <button type="button" class="btn btn-outline btn-sm" style="color: var(--danger);" onclick="Mercado.openDeleteCompraModal(${c.id})">🗑️</button>
            </div>
          </div>
        `).join('');
      }
    }

    if (finEl) {
      if (this.state.finalizadas.length === 0) {
        finEl.innerHTML = '<div style="color: var(--text-muted); font-size: 13px;">Nenhuma compra finalizada ainda.</div>';
      } else {
        finEl.innerHTML = this.state.finalizadas.map(c => `
          <div class="mercado-list-row">
            <div>
              <div style="font-weight: 700;">${App.escapeHtml(c.mercado_nome)}</div>
              <div style="font-size: 12px; color: var(--text-muted);">
                ${this.formatDate(c.data_compra)} • ${c.itens_count} ite${c.itens_count === 1 ? 'm' : 'ns'}
              </div>
            </div>
            <div style="display: flex; align-items: center; gap: 6px; flex-wrap: wrap;">
              <strong class="tabular-nums" style="margin-right: 4px;">${this.formatMoney(c.total)}</strong>
              <button type="button" class="btn btn-outline btn-sm" onclick="Mercado.openCompra(${c.id})">✏️ Ver/Editar</button>
              <button type="button" class="btn btn-outline btn-sm" onclick="Mercado.openUsarComoListaModal(${c.id})">📋 Usar como lista</button>
              <button type="button" class="btn btn-outline btn-sm" style="color: var(--danger);" onclick="Mercado.openDeleteCompraModal(${c.id})">🗑️</button>
            </div>
          </div>
        `).join('');
      }
    }
  },

  openNovaCompraModal() {
    const sel = document.getElementById('m-nova-mercado');
    const ativos = this.state.mercados.filter(m => m.ativo !== 0);
    if (ativos.length === 0) {
      App.showToast('Cadastre ou ative pelo menos um mercado primeiro.', 'warning');
      this.switchView('config');
      return;
    }
    if (sel) {
      sel.innerHTML = ativos.map(m => `<option value="${m.id}">${App.escapeHtml(m.nome)}</option>`).join('');
    }
    const dt = document.getElementById('m-nova-data');
    if (dt) dt.value = new Date().toISOString().slice(0, 10);
    App.toggleModal('modal-mercado-nova-compra', true);
  },

  async createNovaCompra() {
    const btn = document.getElementById('btn-m-nova-compra-submit');
    if (btn) btn.disabled = true;
    try {
      const mercado_id = parseInt(document.getElementById('m-nova-mercado').value, 10);
      const data_compra = document.getElementById('m-nova-data').value;
      const res = await API.createCompraMercado({ mercado_id, data_compra });
      App.toggleModal('modal-mercado-nova-compra', false);
      this.state.currentCompra = res;
      this.state.editedItens = null;
      await this.loadComprasLists();
      this.switchView('carrinho');
      App.showToast('Rascunho iniciado!', 'success');
    } catch (err) {
      App.showToast(err.message || 'Erro ao iniciar compra.', 'danger');
    } finally {
      if (btn) btn.disabled = false;
    }
  },

  async openCompra(id) {
    try {
      const detalhes = await API.getCompraMercado(id);
      this.state.currentCompra = detalhes;
      if (detalhes.compra.status === 'finalizada') {
        this.state.editedItens = detalhes.itens.map(it => ({ ...it }));
      } else {
        this.state.editedItens = null;
      }
      this.switchView('carrinho');
    } catch (err) {
      App.showToast(err.message || 'Erro ao abrir compra.', 'danger');
    }
  },

  // ==================== 2. CARRINHO ====================
  renderCarrinho() {
    const data = this.state.currentCompra;
    if (!data) {
      this.switchView('home');
      return;
    }
    const compra = data.compra;
    const isFinalizada = compra.status === 'finalizada';
    const itens = isFinalizada && this.state.editedItens ? this.state.editedItens : data.itens;

    document.getElementById('mercado-cart-title').textContent = compra.mercado_nome;
    document.getElementById('mercado-cart-subtitle').textContent = `Data: ${this.formatDate(compra.data_compra)}`;
    const badgeEl = document.getElementById('mercado-cart-status-badge');
    if (badgeEl) {
      badgeEl.innerHTML = isFinalizada
        ? '<span class="badge badge-card debito">Finalizada</span>'
        : '<span class="badge badge-revisar">Rascunho (salvo auto)</span>';
    }

    const catSel = document.getElementById('m-item-cat');
    if (catSel) {
      catSel.innerHTML = '<option value="">(Sem categoria)</option>' +
        this.state.categoriasItem.map(c => `<option value="${c.id}">${App.escapeHtml(c.nome)}</option>`).join('');
    }

    // Itens
    const countEl = document.getElementById('mercado-cart-count');
    if (countEl) countEl.textContent = String(itens.length);

    const itemsEl = document.getElementById('mercado-cart-items');
    if (itemsEl) {
      if (itens.length === 0) {
        itemsEl.innerHTML = '<div style="color: var(--text-muted); font-size: 13px; padding: 8px 0;">Carrinho vazio. Adicione o primeiro item acima.</div>';
      } else {
        itemsEl.innerHTML = itens.map((it, idx) => {
          const itemKey = isFinalizada ? idx : it.id;
          const baseTxt = it.preco_base !== null && it.preco_base !== undefined
            ? `${this.formatMoney(it.preco_base)}/${App.escapeHtml(it.unidade_base || '')}`
            : '';
          let compHtml = '';
          if (it.melhor_outro_mercado) {
            const m = it.melhor_outro_mercado;
            const cls = m.mais_barato ? 'color: var(--success); font-weight: 700;' : 'color: var(--text-muted);';
            const tag = m.mais_barato ? '💡 Mais barato: ' : 'Outro mercado: ';
            compHtml = `<div style="font-size: 11px; margin-top: 3px; ${cls}">${tag}${App.escapeHtml(m.mercado_nome)} (${this.formatMoney(m.preco_base)}/${App.escapeHtml(m.unidade_base)} em ${this.formatDate(m.data_compra)})</div>`;
          }
          return `
            <div class="mercado-cart-item">
              <div style="flex: 1; min-width: 0;">
                <div style="font-weight: 700; word-break: break-word;">
                  ${App.escapeHtml(it.produto_nome)}
                  <span style="font-weight: 500; font-size: 12px; color: var(--text-muted);">(${it.medida} ${App.escapeHtml(it.unidade)})</span>
                </div>
                <div style="font-size: 12px; color: var(--text-secondary); margin-top: 2px;">
                  ${it.quantidade} × ${this.formatMoney(it.preco_unitario)}
                  ${baseTxt ? `<span style="margin-left: 6px; color: var(--text-muted);">(${baseTxt})</span>` : ''}
                </div>
                ${compHtml}
              </div>
              <div style="text-align: right; display: flex; flex-direction: column; align-items: flex-end; gap: 6px;">
                <strong class="tabular-nums">${this.formatMoney(it.total_item)}</strong>
                <div style="display: flex; gap: 6px;">
                  <button type="button" class="btn btn-outline btn-sm" onclick="Mercado.openEditItemModal(${itemKey})">✏️</button>
                  <button type="button" class="btn btn-outline btn-sm" style="color: var(--danger);" onclick="Mercado.removeItem(${itemKey})">🗑️</button>
                </div>
              </div>
            </div>
          `;
        }).join('');
      }
    }

    // Total no rodapé fixo
    const totalCentavos = itens.reduce((acc, it) => acc + (it.total_centavos || this.toCentavos(it.total_item)), 0);
    const totalReais = totalCentavos / 100.0;
    const totalEl = document.getElementById('mercado-cart-total');
    if (totalEl) totalEl.textContent = this.formatMoney(totalReais);

    const footerAct = document.getElementById('mercado-footer-actions');
    if (footerAct) {
      if (isFinalizada) {
        footerAct.innerHTML = `<button type="button" class="btn btn-primary mercado-big-btn" onclick="Mercado.openFinalizarModal()">💾 Salvar Alterações</button>`;
      } else {
        footerAct.innerHTML = `<button type="button" class="btn btn-primary mercado-big-btn" onclick="Mercado.openFinalizarModal()" ${itens.length === 0 || totalCentavos <= 0 ? 'disabled' : ''}>✅ Finalizar Compra</button>`;
      }
    }

    // Comparação com outros mercados
    const compCard = document.getElementById('mercado-cart-comparacao-card');
    const compEl = document.getElementById('mercado-cart-comparacao');
    if (compCard && compEl) {
      const comps = data.comparacao_mercados || [];
      if (comps.length === 0) {
        compCard.style.display = 'none';
      } else {
        compCard.style.display = 'block';
        compEl.innerHTML = comps.map(cm => `
          <div class="surface-box-muted" style="margin-bottom: 8px; font-size: 13px;">
            ${App.escapeHtml(cm.texto_resumo)}
          </div>
        `).join('');
      }
    }
  },

  updateAddItemPreview() {
    const q = this.parseDecimal(document.getElementById('m-item-qtd').value);
    const p = this.parseDecimal(document.getElementById('m-item-preco').value);
    const prev = document.getElementById('m-item-preview');
    if (!prev) return;
    if (!isNaN(q) && q > 0 && !isNaN(p) && p >= 0) {
      const cent = Math.round(q * Math.round(p * 100));
      prev.textContent = this.formatMoney(cent / 100.0);
    } else {
      prev.textContent = this.formatMoney(0);
    }
  },

  onProdutoInput() {
    clearTimeout(this.state.suggestTimer);
    const box = document.getElementById('m-item-sugestoes');
    const infoEl = document.getElementById('m-item-ultimo-preco');
    if (infoEl) infoEl.style.display = 'none';
    const q = (document.getElementById('m-item-nome').value || '').trim();
    if (!q || q.length < 2) {
      if (box) box.style.display = 'none';
      return;
    }
    this.state.suggestTimer = setTimeout(async () => {
      try {
        const mercadoId = this.state.currentCompra ? this.state.currentCompra.compra.mercado_id : null;
        const prods = await API.searchProdutosMercado(q, mercadoId);
        if (!box) return;
        if (!prods || prods.length === 0) {
          box.style.display = 'none';
          return;
        }
        box.innerHTML = prods.map(p => {
          const ult = p.ultimo_preco !== null && p.ultimo_preco !== undefined
            ? ` • Último: ${this.formatMoney(p.ultimo_preco)} (${this.formatDate(p.ultima_data)})`
            : '';
          return `
            <div class="mercado-autocomplete-item" onclick='Mercado.selectSugestao(${JSON.stringify(p).replace(/'/g, "&#39;")})'>
              <strong>${App.escapeHtml(p.nome)}</strong> (${p.medida} ${App.escapeHtml(p.unidade)})
              <span style="font-size: 11px; color: var(--text-muted);">${App.escapeHtml(ult)}</span>
            </div>
          `;
        }).join('');
        box.style.display = 'block';
      } catch (_) {}
    }, 200);
  },

  selectSugestao(prod) {
    document.getElementById('m-item-nome').value = prod.nome;
    document.getElementById('m-item-medida').value = prod.medida;
    document.getElementById('m-item-unidade').value = prod.unidade;
    if (prod.categoria_item_id) {
      document.getElementById('m-item-cat').value = String(prod.categoria_item_id);
    }
    const box = document.getElementById('m-item-sugestoes');
    if (box) box.style.display = 'none';

    const infoEl = document.getElementById('m-item-ultimo-preco');
    if (infoEl && prod.ultimo_preco !== null && prod.ultimo_preco !== undefined) {
      infoEl.textContent = `Último preço neste mercado: ${this.formatMoney(prod.ultimo_preco)} em ${this.formatDate(prod.ultima_data)}`;
      infoEl.style.display = 'block';
    }
    const precoInput = document.getElementById('m-item-preco');
    if (precoInput) precoInput.focus();
  },

  async addItem() {
    const btn = document.getElementById('btn-m-add-item');
    if (!this.state.currentCompra || (btn && btn.disabled)) return;

    const nome = (document.getElementById('m-item-nome').value || '').trim();
    const medida = this.parseDecimal(document.getElementById('m-item-medida').value || '1');
    const unidade = document.getElementById('m-item-unidade').value;
    const catVal = document.getElementById('m-item-cat').value;
    const categoria_item_id = catVal ? parseInt(catVal, 10) : null;
    const quantidade = this.parseDecimal(document.getElementById('m-item-qtd').value);
    const preco_unitario = this.parseDecimal(document.getElementById('m-item-preco').value);

    if (!nome || isNaN(medida) || medida <= 0 || isNaN(quantidade) || quantidade <= 0 || isNaN(preco_unitario) || preco_unitario < 0) {
      App.showToast('Preencha nome, medida, quantidade (>0) e preço válidos.', 'danger');
      return;
    }

    if (btn) btn.disabled = true;
    try {
      const compra = this.state.currentCompra.compra;
      if (compra.status === 'finalizada') {
        const precoCent = this.toCentavos(preco_unitario);
        const totalCent = Math.round(quantidade * precoCent);
        this.state.editedItens.push({
          produto_id: null,
          nome,
          produto_nome: nome,
          medida,
          unidade,
          categoria_item_id,
          quantidade,
          preco_centavos: precoCent,
          preco_unitario: precoCent / 100.0,
          total_centavos: totalCent,
          total_item: totalCent / 100.0
        });
        this.renderCarrinho();
      } else {
        const res = await API.addItemMercado(compra.id, {
          nome, medida, unidade, categoria_item_id, quantidade, preco_unitario
        });
        this.state.currentCompra = res;
        await this.loadComprasLists();
        this.renderCarrinho();
      }
      document.getElementById('m-item-nome').value = '';
      document.getElementById('m-item-medida').value = '1';
      document.getElementById('m-item-qtd').value = '1';
      document.getElementById('m-item-preco').value = '';
      document.getElementById('m-item-ultimo-preco').style.display = 'none';
      this.updateAddItemPreview();
      document.getElementById('m-item-nome').focus();
    } catch (err) {
      App.showToast(err.message || 'Erro ao adicionar item.', 'danger');
    } finally {
      if (btn) btn.disabled = false;
    }
  },

  openEditItemModal(key) {
    const isFinalizada = this.state.currentCompra.compra.status === 'finalizada';
    const item = isFinalizada
      ? this.state.editedItens[key]
      : this.state.currentCompra.itens.find(i => i.id === key);
    if (!item) return;

    this.state.editingItemId = key;
    document.getElementById('m-edit-item-nome').textContent = `${item.produto_nome} (${item.medida} ${item.unidade})`;
    document.getElementById('m-edit-item-qtd').value = String(item.quantidade);
    document.getElementById('m-edit-item-preco').value = String(item.preco_unitario);
    App.toggleModal('modal-mercado-edit-item', true);
  },

  async saveEditItem() {
    const btn = document.getElementById('btn-m-edit-item-submit');
    if (btn) btn.disabled = true;
    try {
      const qtd = this.parseDecimal(document.getElementById('m-edit-item-qtd').value);
      const preco = this.parseDecimal(document.getElementById('m-edit-item-preco').value);
      if (isNaN(qtd) || qtd <= 0 || isNaN(preco) || preco < 0) {
        App.showToast('Informe quantidade (>0) e preço válidos.', 'danger');
        return;
      }
      const isFinalizada = this.state.currentCompra.compra.status === 'finalizada';
      const key = this.state.editingItemId;
      if (isFinalizada) {
        const it = this.state.editedItens[key];
        const precoCent = this.toCentavos(preco);
        const totalCent = Math.round(qtd * precoCent);
        it.quantidade = qtd;
        it.preco_centavos = precoCent;
        it.preco_unitario = precoCent / 100.0;
        it.total_centavos = totalCent;
        it.total_item = totalCent / 100.0;
        App.toggleModal('modal-mercado-edit-item', false);
        this.renderCarrinho();
      } else {
        const res = await API.updateItemMercado(this.state.currentCompra.compra.id, key, {
          quantidade: qtd, preco_unitario: preco
        });
        this.state.currentCompra = res;
        App.toggleModal('modal-mercado-edit-item', false);
        await this.loadComprasLists();
        this.renderCarrinho();
      }
    } catch (err) {
      App.showToast(err.message || 'Erro ao editar item.', 'danger');
    } finally {
      if (btn) btn.disabled = false;
    }
  },

  async removeItem(key) {
    const isFinalizada = this.state.currentCompra.compra.status === 'finalizada';
    if (isFinalizada) {
      this.state.editedItens.splice(key, 1);
      this.renderCarrinho();
      return;
    }
    try {
      const res = await API.deleteItemMercado(this.state.currentCompra.compra.id, key);
      this.state.currentCompra = res;
      await this.loadComprasLists();
      this.renderCarrinho();
    } catch (err) {
      App.showToast(err.message || 'Erro ao remover item.', 'danger');
    }
  },

  // ==================== 3. FINALIZAR + CONFERÊNCIA ====================
  _getCartTotalCentavos() {
    const data = this.state.currentCompra;
    const isFinalizada = data.compra.status === 'finalizada';
    const itens = isFinalizada && this.state.editedItens ? this.state.editedItens : data.itens;
    return itens.reduce((acc, it) => acc + (it.total_centavos || this.toCentavos(it.total_item)), 0);
  },

  openFinalizarModal() {
    const totalCent = this._getCartTotalCentavos();
    if (totalCent <= 0) {
      App.showToast('A compra precisa ter valor maior que zero.', 'danger');
      return;
    }
    const activeCards = (App.state.cards || []).filter(c => c.ativo !== 0);
    if (activeCards.length === 0) {
      App.showToast('Cadastre pelo menos uma forma de pagamento em Ajustes.', 'warning');
      return;
    }

    const existingPays = this.state.currentCompra.pagamentos || [];
    if (existingPays.length > 0 && this.state.currentCompra.compra.status === 'finalizada') {
      this.state.pagamentosForm = existingPays.map(p => ({
        cartao_id: p.cartao_id,
        valor_str: (p.valor_centavos / 100.0).toFixed(2),
        parcelado: p.parcelado === 1,
        total_parcelas: p.total_parcelas || 2
      }));
    } else {
      this.state.pagamentosForm = [{
        cartao_id: activeCards[0].id,
        valor_str: (totalCent / 100.0).toFixed(2),
        parcelado: false,
        total_parcelas: 2
      }];
    }

    document.getElementById('m-fin-total-display').textContent = this.formatMoney(totalCent / 100.0);
    document.getElementById('m-fin-step-1').style.display = 'block';
    document.getElementById('m-fin-step-2').style.display = 'none';
    document.getElementById('m-fin-error').style.display = 'none';
    this.renderPagamentosRows();
    App.toggleModal('modal-mercado-finalizar', true);
  },

  addPagamentoRow() {
    const activeCards = (App.state.cards || []).filter(c => c.ativo !== 0);
    if (activeCards.length === 0) return;
    const totalCent = this._getCartTotalCentavos();
    const somaAtual = this.state.pagamentosForm.reduce((acc, p) => acc + this.toCentavos(p.valor_str), 0);
    const falta = Math.max(0, totalCent - somaAtual);
    this.state.pagamentosForm.push({
      cartao_id: activeCards[0].id,
      valor_str: (falta / 100.0).toFixed(2),
      parcelado: false,
      total_parcelas: 2
    });
    this.renderPagamentosRows();
  },

  removePagamentoRow(idx) {
    if (this.state.pagamentosForm.length <= 1) return;
    this.state.pagamentosForm.splice(idx, 1);
    this.renderPagamentosRows();
  },

  renderPagamentosRows() {
    const activeCards = (App.state.cards || []).filter(c => c.ativo !== 0);
    const container = document.getElementById('m-fin-pagamentos-list');
    if (!container) return;

    container.innerHTML = this.state.pagamentosForm.map((p, idx) => {
      const card = activeCards.find(c => c.id === p.cartao_id) || activeCards[0];
      const isCredito = card && card.tipo === 'credito';
      return `
        <div class="surface-box-muted" style="margin-bottom: 10px;">
          <div style="display: grid; grid-template-columns: 1fr 120px auto; gap: 8px; align-items: end;">
            <div>
              <label class="form-label" style="font-size: 11px;">Forma #${idx + 1}</label>
              <select class="form-control" onchange="Mercado.onPagamentoChange(${idx}, 'cartao_id', this.value)">
                ${activeCards.map(c => `<option value="${c.id}" ${c.id === p.cartao_id ? 'selected' : ''}>${App.escapeHtml(c.nome)} (${App.escapeHtml(App.formatTipoForma(c.tipo))})</option>`).join('')}
              </select>
            </div>
            <div>
              <label class="form-label" style="font-size: 11px;">Valor (R$)</label>
              <input type="text" class="form-control" inputmode="decimal" value="${App.escapeHtml(p.valor_str)}" oninput="Mercado.onPagamentoChange(${idx}, 'valor_str', this.value)">
            </div>
            <div>
              ${this.state.pagamentosForm.length > 1 ? `<button type="button" class="btn btn-outline btn-sm" style="color: var(--danger);" onclick="Mercado.removePagamentoRow(${idx})">🗑️</button>` : ''}
            </div>
          </div>
          ${isCredito ? `
            <div style="margin-top: 8px; display: flex; align-items: center; gap: 10px; flex-wrap: wrap;">
              <label class="checkbox-group" style="font-size: 12px;">
                <input type="checkbox" ${p.parcelado ? 'checked' : ''} onchange="Mercado.onPagamentoChange(${idx}, 'parcelado', this.checked)">
                <span>Parcelar?</span>
              </label>
              ${p.parcelado ? `
                <select class="form-control" style="width: 110px;" onchange="Mercado.onPagamentoChange(${idx}, 'total_parcelas', this.value)">
                  ${Array.from({ length: 23 }, (_, k) => k + 2).map(n => `<option value="${n}" ${n === p.total_parcelas ? 'selected' : ''}>${n}x</option>`).join('')}
                </select>
              ` : ''}
            </div>
          ` : ''}
        </div>
      `;
    }).join('');

    this.updatePagamentoDiff();
  },

  onPagamentoChange(idx, field, val) {
    const p = this.state.pagamentosForm[idx];
    if (!p) return;
    if (field === 'cartao_id') {
      p.cartao_id = parseInt(val, 10);
      this.renderPagamentosRows();
    } else if (field === 'valor_str') {
      p.valor_str = val;
      this.updatePagamentoDiff();
    } else if (field === 'parcelado') {
      p.parcelado = Boolean(val);
      this.renderPagamentosRows();
    } else if (field === 'total_parcelas') {
      p.total_parcelas = parseInt(val, 10) || 2;
    }
  },

  updatePagamentoDiff() {
    const totalCent = this._getCartTotalCentavos();
    const somaCent = this.state.pagamentosForm.reduce((acc, p) => acc + this.toCentavos(p.valor_str), 0);
    const diffCent = totalCent - somaCent;
    const box = document.getElementById('m-fin-diff-box');
    const btnNext = document.getElementById('btn-m-fin-next');

    if (box) {
      if (diffCent === 0 && somaCent > 0) {
        box.style.color = 'var(--success)';
        box.textContent = '✅ Soma exata! Tudo pronto para conferir.';
      } else if (diffCent > 0) {
        box.style.color = 'var(--danger)';
        box.textContent = `⚠️ Falta alocar ${this.formatMoney(diffCent / 100.0)} para completar o total.`;
      } else {
        box.style.color = 'var(--danger)';
        box.textContent = `⚠️ Passou ${this.formatMoney(Math.abs(diffCent) / 100.0)} do total da compra.`;
      }
    }
    if (btnNext) {
      btnNext.disabled = !(diffCent === 0 && somaCent > 0 && this.state.pagamentosForm.every(p => this.toCentavos(p.valor_str) > 0));
    }
  },

  goToConferencia() {
    const data = this.state.currentCompra;
    const compra = data.compra;
    const isFinalizada = compra.status === 'finalizada';
    const itens = isFinalizada && this.state.editedItens ? this.state.editedItens : data.itens;
    const totalCent = this._getCartTotalCentavos();
    const activeCards = (App.state.cards || []).filter(c => c.ativo !== 0);

    const pagLinhas = this.state.pagamentosForm.map(p => {
      const c = activeCards.find(x => x.id === p.cartao_id);
      const nome = c ? c.nome : `Forma #${p.cartao_id}`;
      const v = this.toCentavos(p.valor_str) / 100.0;
      const parc = (c && c.tipo === 'credito' && p.parcelado) ? ` em ${p.total_parcelas}x` : ' (à vista)';
      return `<li>${App.escapeHtml(nome)}: <strong>${this.formatMoney(v)}</strong>${App.escapeHtml(parc)}</li>`;
    }).join('');

    document.getElementById('m-fin-conferencia-resumo').innerHTML = `
      <div><strong>Mercado:</strong> ${App.escapeHtml(compra.mercado_nome)}</div>
      <div><strong>Data:</strong> ${this.formatDate(compra.data_compra)}</div>
      <div><strong>Quantidade de itens:</strong> ${itens.length}</div>
      <div><strong>Total:</strong> ${this.formatMoney(totalCent / 100.0)}</div>
      <div style="margin-top: 6px;"><strong>Divisão do pagamento:</strong>
        <ul style="margin: 4px 0 0 18px; padding: 0;">${pagLinhas}</ul>
      </div>
    `;
    document.getElementById('m-fin-error').style.display = 'none';
    document.getElementById('m-fin-step-1').style.display = 'none';
    document.getElementById('m-fin-step-2').style.display = 'block';
  },

  backToPagamentoStep() {
    document.getElementById('m-fin-step-2').style.display = 'none';
    document.getElementById('m-fin-step-1').style.display = 'block';
  },

  async confirmarFinalizacao() {
    if (this.state.isSubmitting) return;
    const btn = document.getElementById('btn-m-fin-confirm');
    const btnBack = document.getElementById('btn-m-fin-back');
    const errEl = document.getElementById('m-fin-error');
    const origText = btn ? btn.textContent : '';

    this.state.isSubmitting = true;
    if (btn) {
      btn.disabled = true;
      btn.textContent = 'Salvando...';
    }
    if (btnBack) btnBack.disabled = true;
    if (errEl) errEl.style.display = 'none';

    try {
      const activeCards = (App.state.cards || []).filter(c => c.ativo !== 0);
      const pagamentos = this.state.pagamentosForm.map(p => {
        const c = activeCards.find(x => x.id === p.cartao_id);
        const isCred = c && c.tipo === 'credito';
        return {
          cartao_id: p.cartao_id,
          valor: this.toCentavos(p.valor_str) / 100.0,
          parcelado: isCred && p.parcelado ? 1 : 0,
          total_parcelas: isCred && p.parcelado ? p.total_parcelas : 1
        };
      });

      const compra = this.state.currentCompra.compra;
      let res;
      if (compra.status === 'finalizada') {
        const itensPayload = (this.state.editedItens || []).map(it => ({
          produto_id: it.produto_id || undefined,
          nome: it.nome || it.produto_nome,
          medida: it.medida,
          unidade: it.unidade,
          categoria_item_id: it.categoria_item_id,
          quantidade: it.quantidade,
          preco_unitario: it.preco_unitario
        }));
        res = await API.updateCompraMercado(compra.id, {
          mercado_id: compra.mercado_id,
          data_compra: compra.data_compra,
          itens: itensPayload,
          pagamentos
        });
      } else {
        res = await API.finalizarCompraMercado(compra.id, pagamentos);
      }

      this.state.currentCompra = res;
      this.state.editedItens = null;
      App.toggleModal('modal-mercado-finalizar', false);
      App.showToast('Compra salva e lançada no mês!', 'success');
      await this.loadComprasLists();
      await App.loadInitialData();
      await App.loadCurrentMonthData();
      this.switchView('home');
    } catch (err) {
      const msg = (err && err.message) ? err.message : 'Erro ao finalizar compra.';
      if (errEl) {
        errEl.textContent = msg;
        errEl.style.display = 'block';
      }
      App.showToast(msg, 'danger');
    } finally {
      this.state.isSubmitting = false;
      if (btn) {
        btn.disabled = false;
        btn.textContent = origText;
      }
      if (btnBack) btnBack.disabled = false;
    }
  },

  // ==================== 4. USAR COMO LISTA & APAGAR ====================
  openUsarComoListaModal(compraId) {
    this.state.usarListaCompraId = compraId;
    const ativos = this.state.mercados.filter(m => m.ativo !== 0);
    const sel = document.getElementById('m-lista-modal-mercado');
    if (sel) {
      sel.innerHTML = ativos.map(m => `<option value="${m.id}">${App.escapeHtml(m.nome)}</option>`).join('');
    }
    App.toggleModal('modal-mercado-usar-lista', true);
  },

  async confirmUsarComoLista() {
    const btn = document.getElementById('btn-m-usar-lista-submit');
    if (btn) btn.disabled = true;
    try {
      const mercado_id = parseInt(document.getElementById('m-lista-modal-mercado').value, 10);
      const preco_modo = document.getElementById('m-lista-modal-preco-modo').value;
      const res = await API.usarComoListaMercado(this.state.usarListaCompraId, { mercado_id, preco_modo });
      App.toggleModal('modal-mercado-usar-lista', false);
      this.state.currentCompra = res;
      this.state.editedItens = null;
      await this.loadComprasLists();
      this.switchView('carrinho');
      App.showToast('Novo rascunho criado a partir da lista!', 'success');
    } catch (err) {
      App.showToast(err.message || 'Erro ao copiar lista.', 'danger');
    } finally {
      if (btn) btn.disabled = false;
    }
  },

  openDeleteCompraModal(compraId) {
    const compra = [...this.state.rascunhos, ...this.state.finalizadas].find(c => c.id === compraId);
    if (!compra) return;
    this.state.deletingCompra = compra;
    const lancTxt = compra.status === 'finalizada'
      ? `<div><strong>Lançamentos vinculados que serão apagados:</strong> ${compra.lancamentos_count || 0}</div>`
      : '<div><em>Rascunho ainda não lançado no mês.</em></div>';

    document.getElementById('m-del-summary').innerHTML = `
      <div><strong>Mercado:</strong> ${App.escapeHtml(compra.mercado_nome)}</div>
      <div><strong>Data:</strong> ${this.formatDate(compra.data_compra)}</div>
      <div><strong>Total:</strong> ${this.formatMoney(compra.total)}</div>
      ${lancTxt}
    `;
    document.getElementById('m-del-error').style.display = 'none';
    const btn = document.getElementById('btn-m-del-confirm');
    if (btn) btn.disabled = false;
    App.toggleModal('modal-mercado-confirm-delete', true);
  },

  async confirmDeleteCompra() {
    if (!this.state.deletingCompra) return;
    const btn = document.getElementById('btn-m-del-confirm');
    const errEl = document.getElementById('m-del-error');
    if (btn) btn.disabled = true;
    if (errEl) errEl.style.display = 'none';

    try {
      const id = this.state.deletingCompra.id;
      const wasFinalizada = this.state.deletingCompra.status === 'finalizada';
      await API.deleteCompraMercado(id);
      if (this.state.currentCompra && this.state.currentCompra.compra.id === id) {
        this.state.currentCompra = null;
        this.state.editedItens = null;
      }
      App.toggleModal('modal-mercado-confirm-delete', false);
      App.showToast('Compra apagada com sucesso!', 'success');
      await this.loadComprasLists();
      if (wasFinalizada) {
        await App.loadCurrentMonthData();
      }
      this.switchView('home');
    } catch (err) {
      const msg = (err && err.message) ? err.message : 'Erro ao apagar compra.';
      if (errEl) {
        errEl.textContent = msg;
        errEl.style.display = 'block';
      }
      App.showToast(msg, 'danger');
      if (btn) btn.disabled = false;
    }
  },

  // ==================== 5. LISTA & COMPARAÇÃO ====================
  onListaProdutoInput() {
    clearTimeout(this.state.listaSuggestTimer);
    const box = document.getElementById('m-lista-sugestoes');
    const q = (document.getElementById('m-lista-nome').value || '').trim();
    if (!q || q.length < 2) {
      if (box) box.style.display = 'none';
      return;
    }
    this.state.listaSuggestTimer = setTimeout(async () => {
      try {
        const prods = await API.searchProdutosMercado(q);
        if (!box) return;
        if (!prods || prods.length === 0) {
          box.style.display = 'none';
          return;
        }
        box.innerHTML = prods.map(p => `
          <div class="mercado-autocomplete-item" onclick='Mercado.selectListaSugestao(${JSON.stringify(p).replace(/'/g, "&#39;")})'>
            <strong>${App.escapeHtml(p.nome)}</strong> (${p.medida} ${App.escapeHtml(p.unidade)})
          </div>
        `).join('');
        box.style.display = 'block';
      } catch (_) {}
    }, 200);
  },

  selectListaSugestao(prod) {
    document.getElementById('m-lista-nome').value = prod.nome;
    document.getElementById('m-lista-medida').value = prod.medida;
    document.getElementById('m-lista-unidade').value = prod.unidade;
    const box = document.getElementById('m-lista-sugestoes');
    if (box) box.style.display = 'none';
  },

  addListaItem() {
    const nome = (document.getElementById('m-lista-nome').value || '').trim();
    const medida = this.parseDecimal(document.getElementById('m-lista-medida').value || '1');
    const unidade = document.getElementById('m-lista-unidade').value;
    const quantidade = this.parseDecimal(document.getElementById('m-lista-qtd').value || '1');
    if (!nome || isNaN(medida) || medida <= 0 || isNaN(quantidade) || quantidade <= 0) {
      App.showToast('Informe produto, medida e quantidade válidos.', 'danger');
      return;
    }
    this.state.listaItens.push({ nome, medida, unidade, quantidade });
    document.getElementById('m-lista-nome').value = '';
    document.getElementById('m-lista-qtd').value = '1';
    this.renderLista();
  },

  removeListaItem(idx) {
    this.state.listaItens.splice(idx, 1);
    this.renderLista();
  },

  limparLista() {
    this.state.listaItens = [];
    const resCard = document.getElementById('mercado-lista-resultado-card');
    if (resCard) resCard.style.display = 'none';
    this.renderLista();
  },

  renderLista() {
    const el = document.getElementById('mercado-lista-itens');
    if (!el) return;
    if (this.state.listaItens.length === 0) {
      el.innerHTML = '<div style="color: var(--text-muted); font-size: 13px;">Nenhum item na lista de comparação.</div>';
      return;
    }
    el.innerHTML = this.state.listaItens.map((it, idx) => `
      <div class="mercado-list-row">
        <div>
          <strong>${App.escapeHtml(it.nome)}</strong> (${it.medida} ${App.escapeHtml(it.unidade)}) × ${it.quantidade}
        </div>
        <button type="button" class="btn btn-outline btn-sm" style="color: var(--danger);" onclick="Mercado.removeListaItem(${idx})">🗑️</button>
      </div>
    `).join('');
  },

  async compararLista() {
    if (this.state.listaItens.length === 0) {
      App.showToast('Adicione pelo menos um item à lista.', 'warning');
      return;
    }
    const btn = document.getElementById('btn-m-comparar-lista');
    if (btn) btn.disabled = true;
    try {
      const res = await API.compararListaMercado(this.state.listaItens);
      const card = document.getElementById('mercado-lista-resultado-card');
      const box = document.getElementById('mercado-lista-resultado');
      if (card) card.style.display = 'block';
      if (box) {
        box.innerHTML = (res.mercados || []).map(m => `
          <div class="surface-box-muted" style="margin-bottom: 10px;">
            <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 6px;">
              <strong>${App.escapeHtml(m.mercado_nome)}</strong>
              <strong class="tabular-nums" style="font-size: 16px;">${this.formatMoney(m.total_estimado)}</strong>
            </div>
            <div style="font-size: 12px; color: var(--text-muted); margin-top: 2px;">
              ${m.itens_com_preco} com preço • <strong style="color: ${m.itens_sem_preco > 0 ? 'var(--warning)' : 'var(--success)'};">${m.itens_sem_preco} sem preço</strong>
            </div>
            <div style="margin-top: 6px; font-size: 12px;">
              ${m.itens.map(i => i.sem_preco
                ? `<div>• ${App.escapeHtml(i.nome)}: <em>sem preço</em></div>`
                : `<div>• ${App.escapeHtml(i.nome)}: ${this.formatMoney(i.preco_unitario)} (${this.formatMoney(i.preco_base)}/${App.escapeHtml(i.unidade_base)} em ${this.formatDate(i.data_compra)})</div>`
              ).join('')}
            </div>
          </div>
        `).join('');
      }
    } catch (err) {
      App.showToast(err.message || 'Erro ao comparar lista.', 'danger');
    } finally {
      if (btn) btn.disabled = false;
    }
  },

  // ==================== 6. MERCADOS & CATEGORIAS ====================
  renderConfig() {
    const mEl = document.getElementById('mercado-config-mercados');
    const cEl = document.getElementById('mercado-config-cats');

    if (mEl) {
      mEl.innerHTML = this.state.mercados.map(m => `
        <div class="mercado-list-row">
          <div>
            <strong>${App.escapeHtml(m.nome)}</strong>
            <span class="badge ${m.ativo ? 'badge-card debito' : 'badge-revisar'}" style="margin-left: 6px;">${m.ativo ? 'Ativo' : 'Inativo'}</span>
          </div>
          <div style="display: flex; gap: 6px; flex-wrap: wrap;">
            <button type="button" class="btn btn-outline btn-sm" onclick="Mercado.renameMercado(${m.id})">✏️</button>
            <button type="button" class="btn btn-outline btn-sm" onclick="Mercado.toggleMercadoAtivo(${m.id})">${m.ativo ? 'Desativar' : 'Ativar'}</button>
            <button type="button" class="btn btn-outline btn-sm" style="color: var(--danger);" onclick="Mercado.deleteMercado(${m.id})">🗑️</button>
          </div>
        </div>
      `).join('');
    }

    if (cEl) {
      cEl.innerHTML = this.state.categoriasItem.map(c => `
        <div class="mercado-list-row">
          <strong>${App.escapeHtml(c.nome)}</strong>
          <div style="display: flex; gap: 6px;">
            <button type="button" class="btn btn-outline btn-sm" onclick="Mercado.renameCatItem(${c.id})">✏️</button>
            <button type="button" class="btn btn-outline btn-sm" style="color: var(--danger);" onclick="Mercado.deleteCatItem(${c.id})">🗑️</button>
          </div>
        </div>
      `).join('');
    }
  },

  async addMercadoPrompt() {
    const nome = prompt('Nome do novo mercado:');
    if (!nome || !nome.trim()) return;
    try {
      await API.createMercado({ nome: nome.trim() });
      await this.loadBaseData();
      this.renderConfig();
      App.showToast('Mercado adicionado!', 'success');
    } catch (err) {
      App.showToast(err.message || 'Erro ao adicionar mercado.', 'danger');
    }
  },

  async renameMercado(id) {
    const m = this.state.mercados.find(x => x.id === id);
    if (!m) return;
    const nome = prompt('Novo nome do mercado:', m.nome);
    if (!nome || !nome.trim()) return;
    try {
      await API.updateMercado(id, { nome: nome.trim(), ativo: m.ativo });
      await this.loadBaseData();
      this.renderConfig();
    } catch (err) {
      App.showToast(err.message || 'Erro ao renomear mercado.', 'danger');
    }
  },

  async toggleMercadoAtivo(id) {
    const m = this.state.mercados.find(x => x.id === id);
    if (!m) return;
    try {
      await API.updateMercado(id, { nome: m.nome, ativo: m.ativo ? 0 : 1 });
      await this.loadBaseData();
      this.renderConfig();
    } catch (err) {
      App.showToast(err.message || 'Erro ao atualizar mercado.', 'danger');
    }
  },

  async deleteMercado(id) {
    if (!confirm('Deseja apagar este mercado?')) return;
    try {
      await API.deleteMercado(id);
      await this.loadBaseData();
      this.renderConfig();
      App.showToast('Mercado apagado!', 'success');
    } catch (err) {
      App.showToast(err.message || 'Erro ao apagar mercado.', 'danger');
    }
  },

  async addCatItemPrompt() {
    const nome = prompt('Nome da nova categoria de item:');
    if (!nome || !nome.trim()) return;
    try {
      await API.createCategoriaItem({ nome: nome.trim() });
      await this.loadBaseData();
      this.renderConfig();
      App.showToast('Categoria adicionada!', 'success');
    } catch (err) {
      App.showToast(err.message || 'Erro ao adicionar categoria.', 'danger');
    }
  },

  async renameCatItem(id) {
    const c = this.state.categoriasItem.find(x => x.id === id);
    if (!c) return;
    const nome = prompt('Novo nome da categoria:', c.nome);
    if (!nome || !nome.trim()) return;
    try {
      await API.updateCategoriaItem(id, { nome: nome.trim() });
      await this.loadBaseData();
      this.renderConfig();
    } catch (err) {
      App.showToast(err.message || 'Erro ao renomear categoria.', 'danger');
    }
  },

  async deleteCatItem(id) {
    if (!confirm('Deseja apagar esta categoria de item?')) return;
    try {
      await API.deleteCategoriaItem(id);
      await this.loadBaseData();
      this.renderConfig();
      App.showToast('Categoria apagada!', 'success');
    } catch (err) {
      App.showToast(err.message || 'Erro ao apagar categoria.', 'danger');
    }
  }
};
