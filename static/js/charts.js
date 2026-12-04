/**
 * Native Canvas Chart Engine for OpenKofre
 * Leve, 100% autônomo (sem dependências externas) e conectado aos tokens do tema ativo.
 */

const Charts = {
  getThemeColors() {
    const cs = getComputedStyle(document.documentElement);
    const get = (name, fallback) => (cs.getPropertyValue(name) || '').trim() || fallback;
    return {
      bgMain: get('--bg-main', '#111A2C'),
      bgSurface: get('--bg-surface', '#1B2842'),
      bgSurfaceAlt: get('--bg-surface-alt', '#233354'),
      border: get('--border', '#2C3E63'),
      textPrimary: get('--text-primary', '#EDF2F8'),
      textSecondary: get('--text-secondary', '#97A8C2'),
      accent: get('--accent', '#7DA6D6'),
      accentHover: get('--accent-hover', '#94B9E3'),
      chartPrimary: get('--chart-primary', '') || get('--accent', '#7DA6D6'),
      chartSecondary: get('--chart-secondary', '') || get('--accent-hover', '#94B9E3'),
      income: get('--income', '#4CC38A'),
      expense: get('--expense', '#E06C75'),
      warning: get('--warning', '#E5B567'),
    };
  },

  hexToRgba(color, alpha) {
    const c = (color || '').trim();
    if (c.startsWith('#')) {
      let hex = c.slice(1);
      if (hex.length === 3) {
        hex = hex.split('').map(ch => ch + ch).join('');
      }
      if (hex.length === 6) {
        const r = parseInt(hex.slice(0, 2), 16);
        const g = parseInt(hex.slice(2, 4), 16);
        const b = parseInt(hex.slice(4, 6), 16);
        return `rgba(${r}, ${g}, ${b}, ${alpha})`;
      }
    }
    return `rgba(125, 166, 214, ${alpha})`;
  },

  formatCurrency(val) {
    const moeda = (window.App && window.App.moeda) ? window.App.moeda : 'BRL';
    try {
      return (val || 0).toLocaleString('pt-BR', { style: 'currency', currency: moeda });
    } catch (_) {
      return (val || 0).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
    }
  },

  attachTooltip(canvas, hitTestFn) {
    const box = canvas.parentElement;
    if (!box) return;
    let tip = box.querySelector('.chart-tooltip');
    if (!tip) {
      tip = document.createElement('div');
      tip.className = 'chart-tooltip';
      box.appendChild(tip);
    }

    canvas.onmousemove = (e) => {
      const rect = canvas.getBoundingClientRect();
      const mx = e.clientX - rect.left;
      const my = e.clientY - rect.top;
      const hit = hitTestFn(mx, my);
      if (hit) {
        tip.textContent = hit.text;
        tip.style.left = `${Math.min(mx + 10, rect.width - 140)}px`;
        tip.style.top = `${Math.max(my - 32, 4)}px`;
        tip.classList.add('visible');
      } else {
        tip.classList.remove('visible');
      }
    };
    canvas.onmouseleave = () => {
      tip.classList.remove('visible');
    };
  },

  // 1. Donut Chart (Gastos por Categoria)
  renderDonut(canvasId, data, total) {
    const canvas = document.getElementById(canvasId);
    if (!canvas) return;
    const t = this.getThemeColors();
    const ctx = canvas.getContext('2d');
    const width = canvas.width = canvas.parentElement.clientWidth || 300;
    const height = canvas.height = 220;

    ctx.clearRect(0, 0, width, height);

    if (!data || data.length === 0 || total <= 0) {
      ctx.fillStyle = t.textSecondary;
      ctx.font = '14px sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText('Nenhum gasto registrado neste mês', width / 2, height / 2);
      this.attachTooltip(canvas, () => null);
      return;
    }

    const centerX = width / 2;
    const centerY = height / 2;
    const outerRadius = Math.min(centerX, centerY) - 15;
    const innerRadius = outerRadius * 0.62;

    let startAngle = -0.5 * Math.PI;
    const slices = [];

    data.forEach(item => {
      const sliceAngle = (item.total / total) * 2 * Math.PI;
      const endAngle = startAngle + sliceAngle;

      ctx.beginPath();
      ctx.arc(centerX, centerY, outerRadius, startAngle, endAngle);
      ctx.arc(centerX, centerY, innerRadius, endAngle, startAngle, true);
      ctx.closePath();

      ctx.fillStyle = item.cor || t.accent;
      ctx.fill();

      ctx.lineWidth = 2;
      ctx.strokeStyle = t.bgSurface;
      ctx.stroke();

      slices.push({
        startAngle,
        endAngle,
        name: item.nome || item.categoria || 'Categoria',
        total: item.total,
      });

      startAngle = endAngle;
    });

    // Inner circle text
    ctx.fillStyle = t.textPrimary;
    ctx.font = 'bold 15px sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(this.formatCurrency(total), centerX, centerY - 6);

    ctx.fillStyle = t.textSecondary;
    ctx.font = '11px sans-serif';
    ctx.fillText('Total Gasto', centerX, centerY + 14);

    this.attachTooltip(canvas, (mx, my) => {
      const dx = mx - centerX;
      const dy = my - centerY;
      const dist = Math.hypot(dx, dy);
      if (dist < innerRadius || dist > outerRadius) return null;
      let ang = Math.atan2(dy, dx);
      if (ang < -0.5 * Math.PI) ang += 2 * Math.PI;
      const hit = slices.find(s => ang >= s.startAngle && ang <= s.endAngle);
      if (!hit) return null;
      const pct = ((hit.total / total) * 100).toFixed(1);
      return { text: `${hit.name}: ${this.formatCurrency(hit.total)} (${pct}%)` };
    });
  },

  // 2. Bar Chart (Gastos por Forma de Pagamento)
  renderBarChart(canvasId, items) {
    const canvas = document.getElementById(canvasId);
    if (!canvas) return;
    const t = this.getThemeColors();
    const ctx = canvas.getContext('2d');
    const width = canvas.width = canvas.parentElement.clientWidth || 300;
    const height = canvas.height = 220;

    ctx.clearRect(0, 0, width, height);

    if (!items || items.length === 0) {
      ctx.fillStyle = t.textSecondary;
      ctx.font = '14px sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText('Sem lançamentos', width / 2, height / 2);
      return;
    }

    const filtered = items.filter(i => (i.total || 0) > 0);
    if (filtered.length === 0) {
      ctx.fillStyle = t.textSecondary;
      ctx.font = '14px sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText('Nenhum gasto registrado', width / 2, height / 2);
      return;
    }

    const maxVal = Math.max(...filtered.map(i => i.total), 1);
    const paddingLeft = 110;
    const paddingRight = 84;
    const paddingTop = 20;
    const rowHeight = Math.min(36, (height - paddingTop * 2) / filtered.length);

    filtered.forEach((item, idx) => {
      const y = paddingTop + idx * rowHeight;
      const barWidth = ((width - paddingLeft - paddingRight) * (item.total / maxVal));

      // Label
      ctx.fillStyle = t.textSecondary;
      ctx.font = '12px sans-serif';
      ctx.textAlign = 'right';
      ctx.textBaseline = 'middle';
      const name = item.cartao ? item.cartao.nome : item.nome;
      ctx.fillText(name, paddingLeft - 10, y + rowHeight / 2);

      // Bar
      ctx.beginPath();
      ctx.roundRect(paddingLeft, y + 4, Math.max(barWidth, 4), rowHeight - 8, 4);
      ctx.fillStyle = (item.cartao && item.cartao.cor) ? item.cartao.cor : (item.cor || t.income);
      ctx.fill();

      // Value text
      ctx.fillStyle = t.textPrimary;
      ctx.font = 'bold 11px sans-serif';
      ctx.textAlign = 'left';
      ctx.fillText(this.formatCurrency(item.total), paddingLeft + barWidth + 8, y + rowHeight / 2);
    });
  },

  // 3. Line/Area Chart (Gastos por Dia do Mês)
  renderDailyChart(canvasId, dias) {
    const canvas = document.getElementById(canvasId);
    if (!canvas) return;
    const t = this.getThemeColors();
    const ctx = canvas.getContext('2d');
    const width = canvas.width = canvas.parentElement.clientWidth || 300;
    const height = canvas.height = 220;

    ctx.clearRect(0, 0, width, height);

    if (!dias || dias.length === 0) {
      ctx.fillStyle = t.textSecondary;
      ctx.font = '14px sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText('Nenhum dado diário', width / 2, height / 2);
      this.attachTooltip(canvas, () => null);
      return;
    }

    const padding = 38;
    const graphWidth = width - padding * 2;
    const graphHeight = height - padding * 2;
    const maxVal = Math.max(...dias.map(d => d.total), 10);

    // Draw grid lines
    ctx.strokeStyle = t.border;
    ctx.lineWidth = 1;
    for (let i = 0; i <= 3; i++) {
      const y = padding + (graphHeight / 3) * i;
      ctx.beginPath();
      ctx.moveTo(padding, y);
      ctx.lineTo(width - padding, y);
      ctx.stroke();

      const val = maxVal - (maxVal / 3) * i;
      ctx.fillStyle = t.textSecondary;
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
      grad.addColorStop(0, this.hexToRgba(t.chartPrimary, 0.35));
      grad.addColorStop(1, this.hexToRgba(t.chartPrimary, 0.0));
      ctx.fillStyle = grad;
      ctx.fill();
    }

    // Draw Line
    ctx.beginPath();
    ctx.strokeStyle = t.chartPrimary;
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
      ctx.fillStyle = t.chartPrimary;
      ctx.fill();
      ctx.strokeStyle = t.bgSurface;
      ctx.lineWidth = 2;
      ctx.stroke();

      const dayStr = p.data.data_compra ? p.data.data_compra.slice(8, 10) : '';
      ctx.fillStyle = t.textSecondary;
      ctx.font = '10px sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText(dayStr, p.x, height - padding + 14);
    });

    this.attachTooltip(canvas, (mx, my) => {
      const hit = points.find(p => Math.hypot(mx - p.x, my - p.y) <= 14);
      if (!hit) return null;
      const dayStr = hit.data.data_compra ? hit.data.data_compra.slice(8, 10) : '';
      return { text: `Dia ${dayStr}: ${this.formatCurrency(hit.data.total)}` };
    });
  },

  // 4. Comparison Bar Chart
  renderMonthComparison(canvasId, mesesList, statsPorMes) {
    const canvas = document.getElementById(canvasId);
    if (!canvas) return;
    const t = this.getThemeColors();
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
    const bars = [];

    data.forEach((d, idx) => {
      const x = padding + (graphWidth / data.length) * idx + ((graphWidth / data.length) - barWidth) / 2;
      const bHeight = (d.total / maxVal) * graphHeight;
      const y = padding + graphHeight - bHeight;

      // Bar
      ctx.beginPath();
      ctx.roundRect(x, y, barWidth, bHeight, [6, 6, 0, 0]);
      ctx.fillStyle = idx === data.length - 1 ? t.chartPrimary : t.chartSecondary;
      ctx.fill();

      // Value label
      ctx.fillStyle = t.textPrimary;
      ctx.font = 'bold 11px sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText(this.formatCurrency(d.total), x + barWidth / 2, y - 6);

      // Month label
      const mLabel = d.mes.slice(5) + '/' + d.mes.slice(2, 4);
      ctx.fillStyle = t.textSecondary;
      ctx.font = '11px sans-serif';
      ctx.fillText(mLabel, x + barWidth / 2, height - padding + 16);

      bars.push({ x, y, w: barWidth, h: bHeight, label: mLabel, total: d.total });
    });

    this.attachTooltip(canvas, (mx, my) => {
      const hit = bars.find(b => mx >= b.x && mx <= b.x + b.w && my >= b.y && my <= b.y + b.h);
      if (!hit) return null;
      return { text: `${hit.label}: ${this.formatCurrency(hit.total)}` };
    });
  }
};
