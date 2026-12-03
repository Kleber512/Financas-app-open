/**
 * API Client para Finanças Pessoais Abertas
 */

const API = {
  getToken() {
    return localStorage.getItem('mf_token') || '';
  },
  
  setToken(token) {
    localStorage.setItem('mf_token', token);
  },
  
  clearToken() {
    localStorage.removeItem('mf_token');
  },
  
  async request(endpoint, options = {}) {
    const headers = options.headers || {};
    headers['Content-Type'] = 'application/json';
    
    const token = this.getToken();
    if (token) {
      headers['Authorization'] = `Bearer ${token}`;
    }
    
    const config = {
      ...options,
      headers
    };
    
    if (config.body && typeof config.body === 'object') {
      config.body = JSON.stringify(config.body);
    }
    
    try {
      const response = await fetch(endpoint, config);
      
      if (response.status === 401 && !endpoint.includes('/api/auth/login')) {
        this.clearToken();
        window.location.reload();
        throw new Error('Sessão expirada. Faça login novamente.');
      }
      
      // Handle download responses like CSV
      const contentType = response.headers.get('content-type');
      if (contentType && contentType.includes('text/csv')) {
        return response.blob();
      }
      
      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.error || 'Erro na requisição.');
      }
      return data;
    } catch (err) {
      console.error(`API Error on ${endpoint}:`, err);
      throw err;
    }
  },
  
  // Auth
  login(email, password) {
    return this.request('/api/auth/login', { method: 'POST', body: { email, password } });
  },
  logout() {
    return this.request('/api/auth/logout', { method: 'POST' });
  },
  getMe() {
    return this.request('/api/auth/me');
  },
  changePassword(old_password, new_password, email) {
    return this.request('/api/auth/change-password', {
      method: 'POST',
      body: { old_password, new_password, email }
    });
  },
  
  // Months
  getMeses() {
    return this.request('/api/meses');
  },
  getMes(mesRef) {
    return this.request(`/api/mes/${mesRef}`);
  },
  iniciarNovoMes(mesRef, rendaFixa, limiteGastos) {
    return this.request('/api/mes/novo', {
      method: 'POST',
      body: { mes_ref: mesRef, renda_fixa: rendaFixa, limite_gastos: limiteGastos }
    });
  },
  updateRendaFixa(mesRef, valor) {
    return this.request(`/api/mes/${mesRef}/renda-fixa`, {
      method: 'POST',
      body: { renda_fixa: valor }
    });
  },
  updateLimiteGastos(mesRef, valor) {
    return this.request(`/api/mes/${mesRef}/limite-gastos`, {
      method: 'POST',
      body: { limite_gastos: valor }
    });
  },
  
  // Lançamentos
  createLancamento(payload) {
    return this.request('/api/lancamentos', { method: 'POST', body: payload });
  },
  updateLancamento(id, payload) {
    return this.request(`/api/lancamentos/${id}`, { method: 'PUT', body: payload });
  },
  deleteLancamento(id, escopo = 'single') {
    const query = escopo === 'grupo' ? '?escopo=grupo' : '';
    return this.request(`/api/lancamentos/${id}${query}`, { method: 'DELETE' });
  },
  
  // Categorias
  getCategorias() {
    return this.request('/api/categorias');
  },
  createCategoria(payload) {
    return this.request('/api/categorias', { method: 'POST', body: payload });
  },
  updateCategoria(id, payload) {
    return this.request(`/api/categorias/${id}`, { method: 'PUT', body: payload });
  },
  setLimiteCategoria(id, mesRef, limite) {
    return this.request(`/api/categorias/${id}/limite`, {
      method: 'POST',
      body: { mes_ref: mesRef, limite }
    });
  },
  
  // Formas de Pagamento (Cartões / Outros)
  getCartoes() {
    return this.request('/api/cartoes');
  },
  createCartao(payload) {
    return this.request('/api/cartoes', { method: 'POST', body: payload });
  },
  updateCartao(id, payload) {
    return this.request(`/api/cartoes/${id}`, { method: 'PUT', body: payload });
  },
  deleteCartao(id) {
    return this.request(`/api/cartoes/${id}`, { method: 'DELETE' });
  },
  getFormasPagamento() {
    return this.getCartoes();
  },
  createFormaPagamento(payload) {
    return this.createCartao(payload);
  },
  updateFormaPagamento(id, payload) {
    return this.updateCartao(id, payload);
  },
  deleteFormaPagamento(id) {
    return this.deleteCartao(id);
  },
  
  // Rendas Extras
  createRendaExtra(payload) {
    return this.request('/api/rendas', { method: 'POST', body: payload });
  },
  deleteRendaExtra(id) {
    return this.request(`/api/rendas/${id}`, { method: 'DELETE' });
  },
  
  // Contas Fixas
  getContasFixas() {
    return this.request('/api/contas-fixas');
  },
  createContaFixa(payload) {
    return this.request('/api/contas-fixas', { method: 'POST', body: payload });
  },
  updateContaFixa(id, payload) {
    return this.request(`/api/contas-fixas/${id}`, { method: 'PUT', body: payload });
  },
  toggleContaFixa(id, mesRef) {
    return this.request(`/api/contas-fixas/${id}/toggle`, {
      method: 'POST',
      body: { mes_ref: mesRef }
    });
  },
  deleteContaFixa(id) {
    return this.request(`/api/contas-fixas/${id}`, { method: 'DELETE' });
  },
  
  // Dívidas
  getDividas() {
    return this.request('/api/dividas');
  },
  createDivida(payload) {
    return this.request('/api/dividas', { method: 'POST', body: payload });
  },
  pagarDivida(id, payload) {
    return this.request(`/api/dividas/${id}/pagamento`, { method: 'POST', body: payload });
  },
  deleteDivida(id) {
    return this.request(`/api/dividas/${id}`, { method: 'DELETE' });
  },
  
  // Reserva
  getReserva() {
    return this.request('/api/reserva');
  },
  movimentarReserva(payload) {
    return this.request('/api/reserva/movimentacao', { method: 'POST', body: payload });
  },
  setMetaReserva(meta) {
    return this.request('/api/reserva/meta', { method: 'POST', body: { meta } });
  },
  
  // Estatísticas
  getEstatisticas() {
    return this.request('/api/estatisticas');
  },
  
  // Lembretes & E-mail
  checkLembretes() {
    return this.request('/api/lembretes/check');
  },
  saveLembretesConfig(payload) {
    return this.request('/api/lembretes/config', { method: 'POST', body: payload });
  },
  testEmail(email) {
    return this.request('/api/lembretes/test-email', { method: 'POST', body: { email } });
  },
  
  // Compras Futuras
  getComprasFuturas() {
    return this.request('/api/compras-futuras');
  },
  createCompraFutura(payload) {
    return this.request('/api/compras-futuras', { method: 'POST', body: payload });
  },
  updateCompraFutura(id, payload) {
    return this.request(`/api/compras-futuras/${id}`, { method: 'PUT', body: payload });
  },
  comprarCompraFutura(id, payload) {
    return this.request(`/api/compras-futuras/${id}/comprar`, { method: 'POST', body: payload });
  },
  deleteCompraFutura(id) {
    return this.request(`/api/compras-futuras/${id}`, { method: 'DELETE' });
  },

  // Backup & Restore
  getBackup() {
    return this.request('/api/backup');
  },
  restoreBackup(data) {
    return this.request('/api/restore', { method: 'POST', body: data });
  },

  // Fatura & Exportação
  getFaturaWhatsApp(params) {
    const qs = new URLSearchParams(params).toString();
    return this.request(`/api/fatura/whatsapp?${qs}`);
  },
  getConfig() {
    return this.request('/api/config');
  },

  // Aba Mercado
  getMercados(ativosOnly = false) {
    return this.request(`/api/mercado/mercados${ativosOnly ? '?ativos=1' : ''}`);
  },
  createMercado(payload) {
    return this.request('/api/mercado/mercados', { method: 'POST', body: payload });
  },
  updateMercado(id, payload) {
    return this.request(`/api/mercado/mercados/${id}`, { method: 'PUT', body: payload });
  },
  deleteMercado(id) {
    return this.request(`/api/mercado/mercados/${id}`, { method: 'DELETE' });
  },

  getCategoriasItem() {
    return this.request('/api/mercado/categorias-item');
  },
  createCategoriaItem(payload) {
    return this.request('/api/mercado/categorias-item', { method: 'POST', body: payload });
  },
  updateCategoriaItem(id, payload) {
    return this.request(`/api/mercado/categorias-item/${id}`, { method: 'PUT', body: payload });
  },
  deleteCategoriaItem(id) {
    return this.request(`/api/mercado/categorias-item/${id}`, { method: 'DELETE' });
  },

  searchProdutosMercado(q = '', mercadoId = null) {
    const params = new URLSearchParams();
    if (q) params.set('q', q);
    if (mercadoId) params.set('mercado_id', String(mercadoId));
    const qs = params.toString();
    return this.request(`/api/mercado/produtos${qs ? '?' + qs : ''}`);
  },

  getComprasMercado(status = '') {
    const qs = status ? `?status=${encodeURIComponent(status)}` : '';
    return this.request(`/api/mercado/compras${qs}`);
  },
  getCompraMercado(id) {
    return this.request(`/api/mercado/compras/${id}`);
  },
  createCompraMercado(payload) {
    return this.request('/api/mercado/compras', { method: 'POST', body: payload });
  },
  updateCompraMercado(id, payload) {
    return this.request(`/api/mercado/compras/${id}`, { method: 'PUT', body: payload });
  },
  deleteCompraMercado(id) {
    return this.request(`/api/mercado/compras/${id}`, { method: 'DELETE' });
  },
  addItemMercado(compraId, payload) {
    return this.request(`/api/mercado/compras/${compraId}/itens`, { method: 'POST', body: payload });
  },
  updateItemMercado(compraId, itemId, payload) {
    return this.request(`/api/mercado/compras/${compraId}/itens/${itemId}`, { method: 'PUT', body: payload });
  },
  deleteItemMercado(compraId, itemId) {
    return this.request(`/api/mercado/compras/${compraId}/itens/${itemId}`, { method: 'DELETE' });
  },
  finalizarCompraMercado(compraId, pagamentos) {
    return this.request(`/api/mercado/compras/${compraId}/finalizar`, {
      method: 'POST',
      body: { pagamentos }
    });
  },
  usarComoListaMercado(compraId, payload) {
    return this.request(`/api/mercado/compras/${compraId}/usar-como-lista`, {
      method: 'POST',
      body: payload
    });
  },
  compararListaMercado(itens) {
    return this.request('/api/mercado/lista-comparar', {
      method: 'POST',
      body: { itens }
    });
  }
};
