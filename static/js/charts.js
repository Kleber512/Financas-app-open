/**
 * Native Canvas Chart Engine for Finanças Pessoais Abertas
 * Leve, 100% autônomo (sem dependências externas) e funciona perfeitamente offline.
 */

const Charts = {
  formatCurrency(val) {
    return (val || 0).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
  },

  // 1. Donut Chart (Gastos por Categoria)
  renderDonut(canvasId, data, total) {
    const canvas = document.getElementById(canvasId);
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    const width = canvas.width = canvas.parentElement.clientWidth || 300;
    const height = canvas.height = 220;
    
    ctx.clearRect(0, 0, width, height);

    if (!data || data.length === 0 || total <= 0) {
      ctx.fillStyle = '#94a3b8';
      ctx.font = '14px sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText('Nenhum gasto registrado neste mês', width / 2, height / 2);
      return;
    }

    const centerX = width / 2;
    const centerY = height / 2;
    const outerRadius = Math.min(centerX, centerY) - 15;
    const innerRadius = outerRadius * 0.62;

    let startAngle = -0.5 * Math.PI;

    data.forEach(item => {
      const sliceAngle = (item.total / total) * 2 * Math.PI;
      const endAngle = startAngle + sliceAngle;

      ctx.beginPath();
      ctx.arc(centerX, centerY, outerRadius, startAngle, endAngle);
      ctx.arc(centerX, centerY, innerRadius, endAngle, startAngle, true);
      ctx.closePath();

      ctx.fillStyle = item.cor || '#4f46e5';
      ctx.fill();

      ctx.lineWidth = 2;
      ctx.strokeStyle = '#1e293b';
      ctx.stroke();

      startAngle = endAngle;
    });

    // Inner circle text
    ctx.fillStyle = '#f8fafc';
    ctx.font = 'bold 15px sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(this.formatCurrency(total), centerX, centerY - 6);

    ctx.fillStyle = '#94a3b8';
    ctx.font = '11px sans-serif';
    ctx.fillText('Total Gasto', centerX, centerY + 14);
  },

  // 2. Bar Chart (Gastos por Cartão)
  renderBarChart(canvasId, items) {
    const canvas = document.getElementById(canvasId);
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    const width = canvas.width = canvas.parentElement.clientWidth || 300;
    const height = canvas.height = 220;
    
    ctx.clearRect(0, 0, width, height);

    if (!items || items.length === 0) {
      ctx.fillStyle = '#94a3b8';
      ctx.font = '14px sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText('Sem lançamentos', width / 2, height / 2);
      return;
    }

    const filtered = items.filter(i => (i.total || 0) > 0);
    if (filtered.length === 0) {
      ctx.fillStyle = '#94a3b8';
      ctx.font = '14px sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText('Nenhum gasto nos cartões', width / 2, height / 2);
      return;
    }

    const maxVal = Math.max(...filtered.map(i => i.total), 1);
    const paddingLeft = 110;
    const paddingRight = 80;
    const paddingTop = 20;
    const rowHeight = Math.min(36, (height - paddingTop * 2) / filtered.length);

    filtered.forEach((item, idx) => {
      const y = paddingTop + idx * rowHeight;
      const barWidth = ((width - paddingLeft - paddingRight) * (item.total / maxVal));

      // Label
      ctx.fillStyle = '#cbd5e1';
      ctx.font = '12px sans-serif';
      ctx.textAlign = 'right';
      ctx.textBaseline = 'middle';
      const name = item.cartao ? item.cartao.nome : item.nome;
      ctx.fillText(name, paddingLeft - 10, y + rowHeight / 2);

      // Bar
      ctx.beginPath();
      ctx.roundRect(paddingLeft, y + 4, Math.max(barWidth, 4), rowHeight - 8, 4);
      ctx.fillStyle = (item.cartao && item.cartao.cor) ? item.cartao.cor : (item.cor || '#10b981');
      ctx.fill();

      // Value text
      ctx.fillStyle = '#f8fafc';
      ctx.font = 'bold 11px sans-serif';
      ctx.textAlign = 'left';
      ctx.fillText(this.formatCurrency(item.total), paddingLeft + barWidth + 8, y + rowHeight / 2);
    });
  },

  // 3. Line/Area Chart (Gastos por Dia do Mês)
  renderDailyChart(canvasId, dias) {
    const canvas = document.getElementById(canvasId);
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    const width = canvas.width = canvas.parentElement.clientWidth || 300;
    const height = canvas.height = 220;
    
    ctx.clearRect(0, 0, width, height);

    if (!dias || dias.length === 0) {
      ctx.fillStyle = '#94a3b8';
      ctx.font = '14px sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText('Nenhum dado diário', width / 2, height / 2);
      return;
    }

    const padding = 35;
    const graphWidth = width - padding * 2;
    const graphHeight = height - padding * 2;
    const maxVal = Math.max(...dias.map(d => d.total), 10);

    // Draw grid lines
    ctx.strokeStyle = '#334155';
    ctx.lineWidth = 1;
    for (let i = 0; i <= 3; i++) {
      const y = padding + (graphHeight / 3) * i;
      ctx.beginPath();
      ctx.moveTo(padding, y);
      ctx.lineTo(width - padding, y);
      ctx.stroke();

      const val = maxVal - (maxVal / 3) * i;
      ctx.fillStyle = '#64748b';
      ctx.font = '10px sans-serif';
      ctx.textAlign = 'right';
      ctx.fillText(Math.round(val), padding - 6, y + 3);
    }

    // Points
    const points = dias.map((d, idx) => {
      const x = padding + (graphWidth / Math.max(dias.length - 1, 1)) * idx;
      const y = padding + graphHeight - (d.total / maxVal) * graphHeight;
      return { x, y, data: d };
    });

    // Fill Area under curve
    if (points.length > 1) {
      ctx.beginPath();
      ctx.moveTo(points[0].x, padding + graphHeight);
      points.forEach(p => ctx.lineTo(p.x, p.y));
      ctx.lineTo(points[points.length - 1].x, padding + graphHeight);
      ctx.closePath();

      const grad = ctx.createLinearGradient(0, padding, 0, height - padding);
      grad.addColorStop(0, 'rgba(56, 189, 248, 0.35)');
      grad.addColorStop(1, 'rgba(56, 189, 248, 0.0)');
      ctx.fillStyle = grad;
      ctx.fill();
    }

    // Draw Line
    ctx.beginPath();
    ctx.strokeStyle = '#38bdf8';
    ctx.lineWidth = 2.5;
    points.forEach((p, idx) => {
      if (idx === 0) ctx.moveTo(p.x, p.y);
      else ctx.lineTo(p.x, p.y);
    });
    ctx.stroke();

    // Draw dots
    points.forEach(p => {
      ctx.beginPath();
      ctx.arc(p.x, p.y, 4, 0, Math.PI * 2);
      ctx.fillStyle = '#38bdf8';
      ctx.fill();
      ctx.strokeStyle = '#0f172a';
      ctx.lineWidth = 2;
      ctx.stroke();

      // Day label
      const dayStr = p.data.data_compra ? p.data.data_compra.slice(8, 10) : '';
      ctx.fillStyle = '#94a3b8';
      ctx.font = '10px sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText(dayStr, p.x, height - padding + 14);
    });
  },

  // 4. Comparison Bar Chart (Setembro vs Outubro vs Novembro)
  renderMonthComparison(canvasId, mesesList, statsPorMes) {
    const canvas = document.getElementById(canvasId);
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    const width = canvas.width = canvas.parentElement.clientWidth || 300;
    const height = canvas.height = 220;
    
    ctx.clearRect(0, 0, width, height);

    if (!mesesList || mesesList.length === 0) return;

    const data = mesesList.map(m => ({
      mes: m,
      total: statsPorMes[m] ? statsPorMes[m].total_gasto : 0
    }));

    const maxVal = Math.max(...data.map(d => d.total), 100);
    const padding = 35;
    const graphWidth = width - padding * 2;
    const graphHeight = height - padding * 2;
    const barWidth = Math.min(48, graphWidth / data.length - 20);

    data.forEach((d, idx) => {
      const x = padding + (graphWidth / data.length) * idx + ((graphWidth / data.length) - barWidth) / 2;
      const bHeight = (d.total / maxVal) * graphHeight;
      const y = padding + graphHeight - bHeight;

      // Bar
      ctx.beginPath();
      ctx.roundRect(x, y, barWidth, bHeight, [6, 6, 0, 0]);
      ctx.fillStyle = idx === data.length - 1 ? '#38bdf8' : '#6366f1';
      ctx.fill();

      // Value label
      ctx.fillStyle = '#f8fafc';
      ctx.font = 'bold 11px sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText(`R$ ${d.total.toFixed(0)}`, x + barWidth / 2, y - 6);

      // Month label
      const mLabel = d.mes.slice(5) + '/' + d.mes.slice(2, 4);
      ctx.fillStyle = '#94a3b8';
      ctx.font = '11px sans-serif';
      ctx.fillText(mLabel, x + barWidth / 2, height - padding + 16);
    });
  }
};
