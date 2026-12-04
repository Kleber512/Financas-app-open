/**
 * Sistema de Temas Semânticos - OpenKofre
 * 4 paletas com persistência em localStorage (mf_theme) e atualização instantânea.
 */
(function () {
  const STORAGE_KEY = 'mf_theme';
  const DEFAULT_THEME = 'glacial';

  const THEMES = {
    botanico: {
      id: 'botanico',
      name: 'Botânico',
      subtitle: 'Claro Orgânico',
      swatches: {
        bg: '#F6F7F2',
        surface: '#FFFFFF',
        accent: '#4F7A52',
      },
      metaThemeColor: '#F6F7F2',
    },
    roxo: {
      id: 'roxo',
      name: 'Roxo',
      subtitle: 'Escuro Fintech',
      swatches: {
        bg: '#0F0D1F',
        surface: '#1A1633',
        accent: '#7C3AED',
      },
      metaThemeColor: '#0F0D1F',
    },
    glacial: {
      id: 'glacial',
      name: 'Glacial',
      subtitle: 'Escuro Tech',
      swatches: {
        bg: '#111A2C',
        surface: '#1B2842',
        accent: '#7DA6D6',
      },
      metaThemeColor: '#111A2C',
    },
    espresso: {
      id: 'espresso',
      name: 'Espresso',
      subtitle: 'Escuro Quente',
      swatches: {
        bg: '#1C130E',
        surface: '#2A1C15',
        accent: '#C88E46',
      },
      metaThemeColor: '#1C130E',
    },
  };

  const LEGACY_ALIASES = {
    ardosia: 'roxo',
  };

  function resolveThemeId(themeId) {
    if (!themeId) return DEFAULT_THEME;
    const mapped = LEGACY_ALIASES[themeId] || themeId;
    return THEMES[mapped] ? mapped : DEFAULT_THEME;
  }

  function getSavedTheme() {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved) {
        const resolved = resolveThemeId(saved);
        if (saved in LEGACY_ALIASES) {
          localStorage.setItem(STORAGE_KEY, resolved);
        }
        return resolved;
      }
    } catch (_) {}
    return DEFAULT_THEME;
  }

  function applyTheme(themeId, persist = true) {
    const id = resolveThemeId(themeId);
    document.documentElement.setAttribute('data-theme', id);

    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) {
      meta.setAttribute('content', THEMES[id].metaThemeColor);
    }

    if (persist) {
      try {
        localStorage.setItem(STORAGE_KEY, id);
      } catch (_) {}
    }

    updateSelectorUI(id);
    updateHeaderShortcut(id);

    // Re-renderiza gráficos se o App já estiver inicializado
    if (window.App && typeof window.App.refreshChartsForTheme === 'function') {
      window.App.refreshChartsForTheme();
    }
  }

  function updateSelectorUI(activeId) {
    const cards = document.querySelectorAll('.theme-option-card');
    cards.forEach((card) => {
      const isSelected = card.getAttribute('data-theme-id') === activeId;
      card.classList.toggle('active', isSelected);
      card.setAttribute('aria-pressed', isSelected ? 'true' : 'false');
    });
  }

  function updateHeaderShortcut(activeId) {
    const btn = document.getElementById('header-theme-btn');
    if (!btn) return;
    const theme = THEMES[activeId] || THEMES[DEFAULT_THEME];
    btn.title = `Tema atual: ${theme.name} (clique para alternar)`;
    const dot = btn.querySelector('.theme-shortcut-dot');
    if (dot) {
      dot.style.background = theme.swatches.accent;
    }
  }

  function renderSelector(containerId = 'theme-selector-grid') {
    const container = document.getElementById(containerId);
    if (!container) return;

    const current = getSavedTheme();
    container.innerHTML = Object.values(THEMES)
      .map((t) => {
        const activeClass = t.id === current ? ' active' : '';
        const pressed = t.id === current ? 'true' : 'false';
        return `
          <button type="button"
                  class="theme-option-card${activeClass}"
                  data-theme-id="${t.id}"
                  aria-pressed="${pressed}"
                  onclick="Themes.setTheme('${t.id}')">
            <div class="theme-swatches" aria-hidden="true">
              <span class="theme-swatch" style="background:${t.swatches.bg};" title="Fundo"></span>
              <span class="theme-swatch" style="background:${t.swatches.surface};" title="Card"></span>
              <span class="theme-swatch" style="background:${t.swatches.accent};" title="Destaque"></span>
            </div>
            <div class="theme-option-meta">
              <span class="theme-option-name">${t.name}</span>
              <span class="theme-option-sub">${t.subtitle}</span>
            </div>
          </button>
        `;
      })
      .join('');
  }

  function cycleTheme() {
    const keys = Object.keys(THEMES);
    const current = document.documentElement.getAttribute('data-theme') || getSavedTheme();
    const idx = keys.indexOf(current);
    const next = keys[(idx + 1) % keys.length];
    applyTheme(next, true);
  }

  window.Themes = {
    THEMES,
    DEFAULT_THEME,
    getSavedTheme,
    setTheme: (id) => applyTheme(id, true),
    cycleTheme,
    renderSelector,
    init() {
      const current = getSavedTheme();
      applyTheme(current, false);
      renderSelector();
    },
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => window.Themes.init());
  } else {
    window.Themes.init();
  }
})();
