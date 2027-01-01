import { showToast } from './utils/toast.js';
import { storage } from './services/storage.js';
import { AssemblerComponent } from './components/assembler.js?v=65';
import { LibraryComponent } from './components/library.js';
import { PlannerComponent } from './components/planner.js';
import { SettingsComponent } from './components/settings.js';
import { PwaInstallComponent } from './components/pwa-install.js?v=2';
import { AuthComponent } from './components/auth.js?v=2';
import { PanelComponent } from './components/panel.js';

class App {
  constructor() {
    this.assembler = new AssemblerComponent('assembler');
    this.library = new LibraryComponent('library');
    this.planner = new PlannerComponent('planner');
    this.settings = new SettingsComponent('settings');
    this.panel = new PanelComponent('panel');
    this.pwaInstall = new PwaInstallComponent('pwa-install-container');
    this.auth = new AuthComponent('auth-container', {
      requireAuth: true,
      onAuthenticated: async () => {
        await this.mountPrivateApp();
        this.updateRoleNavigation();
      },
      onLoggedOut: () => {
        this.updateRoleNavigation();
      },
      onOpenPanel: async (subTab = null) => {
        if (subTab && this.panel) {
          this.panel.adminSubTab = subTab;
        }
        await this.switchTab('panel');
      },
      onSwitchViewAs: async (role) => {
        await this.switchViewAs(role);
      },
      getInstallState: () => ({
        canInstall: this.pwaInstall.canInstall(),
        triggerInstall: () => this.pwaInstall.triggerInstall(),
      })
    });

    this.currentTab = 'assembler';
    this._privateMounted = false;
  }

  async init() {
    this.initServiceWorker();
    await this.auth.init();

    if (this.auth.isAuthorized()) {
      await this.mountPrivateApp();
      this.updateRoleNavigation();
    }
  }

  updateRoleNavigation() {
    const tabPanel = document.getElementById('navTabPanel');
    const tabPanelLabel = document.getElementById('navTabPanelLabel');
    if (!tabPanel) return;

    const role = this.auth.user?.role;
    if (role === 'superadmin' || role === 'nutritionist') {
      tabPanel.hidden = false;
      if (tabPanelLabel) {
        tabPanelLabel.textContent = role === 'superadmin' ? 'Admin' : 'Pacientes';
      }
      tabPanel.title = role === 'superadmin' ? 'Panel de Administración y Alertas' : 'Mis Pacientes y Cupos';
      if (role === 'superadmin') {
        this.refreshAdminAlertBadge();
      } else {
        this._setAdminAlertBadge(0);
      }
    } else {
      tabPanel.hidden = true;
      this._setAdminAlertBadge(0);
      if (this.currentTab === 'panel') {
        this.switchTab('assembler');
      }
    }

    this.renderViewAsBanner();
  }

  renderViewAsBanner() {
    const banner = document.getElementById('viewAsBanner');
    if (!banner) return;

    const user = this.auth.user;
    if (!user || !user.is_impersonating || user.real_role !== 'superadmin') {
      banner.hidden = true;
      banner.innerHTML = '';
      return;
    }

    const role = user.role;
    const roleLabel = role === 'nutritionist' ? 'Nutricionista' : 'Paciente';

    banner.innerHTML = `
      <div class="view-as-banner-inner">
        <span class="view-as-label">
          <strong>Vista previa:</strong> ${roleLabel}
        </span>
        <div class="view-as-actions">
          <button type="button" class="view-as-btn ${role === 'nutritionist' ? 'active' : ''}" data-view-as="nutritionist">Nutri</button>
          <button type="button" class="view-as-btn ${role === 'patient' ? 'active' : ''}" data-view-as="patient">Paciente</button>
          <button type="button" class="view-as-btn is-exit" data-view-as="superadmin">Salir</button>
        </div>
      </div>
    `;
    banner.hidden = false;

    banner.querySelectorAll('button[data-view-as]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const targetRole = btn.getAttribute('data-view-as');
        if (!targetRole || targetRole === role) return;
        await this.switchViewAs(targetRole);
      });
    });
  }

  async switchViewAs(targetRole) {
    if (typeof fetch === 'undefined') return;
    try {
      const res = await fetch('/api/admin/view-as', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'same-origin',
        body: JSON.stringify({ role: targetRole }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        showToast(data.detail || 'No se pudo cambiar la vista de rol', 'error');
        return;
      }

      await this.auth.init();
      this.updateRoleNavigation();

      if (targetRole === 'patient') {
        await this.switchTab('assembler');
      } else if (targetRole === 'nutritionist') {
        await this.switchTab('panel');
      } else {
        if (this.currentTab === 'panel') {
          await this.panel.init(this.auth.user);
        } else {
          await this.assembler.init();
        }
      }

      const label = targetRole === 'superadmin'
        ? 'Volviste a tu vista de Administrador'
        : (targetRole === 'nutritionist'
          ? 'Vista previa activa: Nutricionista (prueba)'
          : 'Vista previa activa: Paciente (prueba)');
      showToast(label, 'info');
    } catch (err) {
      console.warn('⚠️ [ViewAs]: Error cambiando vista de rol:', err);
      showToast('Error de conexión al cambiar vista de rol', 'error');
    }
  }

  _setAdminAlertBadge(count = 0) {
    const num = Math.max(0, Number(count) || 0);
    const badge = document.getElementById('navTabPanelAlertBadge');
    if (badge) {
      if (num > 0) {
        badge.textContent = num > 99 ? '99+' : String(num);
        badge.hidden = false;
      } else {
        badge.textContent = '0';
        badge.hidden = true;
      }
    }
    if (this.auth && typeof this.auth.setAlertCount === 'function') {
      this.auth.setAlertCount(num);
    }
  }

  async refreshAdminAlertBadge() {
    if (typeof fetch === 'undefined') return;
    try {
      const res = await fetch('/api/admin/alerts?status=open', { credentials: 'same-origin' });
      if (res.ok) {
        const data = await res.json();
        this._setAdminAlertBadge(Number(data.open_count || 0));
      }
    } catch {
      // Silencioso en caso de pérdida momentánea de red
    }
  }

  async mountPrivateApp() {
    if (this._privateMounted) return;
    this._privateMounted = true;

    await this.assembler.init();
    await this.library.init();
    await this.planner.init();
    await this.settings.init();
    await this.panel.init(this.auth.user);
    this.pwaInstall.render();
    this.bindEvents();
    if (typeof window !== 'undefined') {
      window.addEventListener('admin:alerts-updated', (e) => {
        this._setAdminAlertBadge(Number(e?.detail?.openCount || 0));
      });
    }
  }

  initServiceWorker() {
    if (typeof window !== 'undefined' && 'serviceWorker' in navigator) {
      let refreshing = false;
      navigator.serviceWorker.addEventListener('controllerchange', () => {
        if (refreshing) return;
        refreshing = true;
        window.location.reload();
      });

      window.addEventListener('load', () => {
        navigator.serviceWorker.register('/sw.js', { scope: '/' })
          .then((reg) => {
            reg.update().catch(() => {});
            console.log('✅ [PWA]: Service Worker registrado con éxito en scope:', reg.scope);
          })
          .catch((err) => {
            console.warn('⚠️ [PWA]: Error al registrar Service Worker:', err);
          });
      });
    }
  }


  bindEvents() {
    // Navegación por pestañas SPA
    document.querySelectorAll('.nav-tab').forEach(tabBtn => {
      tabBtn.addEventListener('click', async (e) => {
        const targetTab = e.currentTarget.getAttribute('data-tab');
        await this.switchTab(targetTab);
      });
    });

    // Botón Exportar JSON (Para migración futura a FastAPI backend)
    const btnExport = document.getElementById('btnExportJSON');
    if (btnExport) {
      btnExport.addEventListener('click', async () => {
        const data = await storage.exportFullData();
        const jsonStr = JSON.stringify(data, null, 2);
        const blob = new Blob([jsonStr], { type: 'application/json' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `mpb_export_${new Date().toISOString().slice(0,10)}.json`;
        a.click();
        URL.revokeObjectURL(url);
      });
    }

    // Botón Reiniciar Datos Seed
    const btnReset = document.getElementById('btnResetSeed');
    if (btnReset) {
      btnReset.addEventListener('click', async () => {
        if (confirm('¿Deseas restablecer todos los datos a los valores iniciales de fábrica?')) {
          await storage.resetToSeed();
          location.reload();
        }
      });
    }
  }

  async switchTab(tabId) {
    this.currentTab = tabId;

    // Actualizar botones de pestaña
    document.querySelectorAll('.nav-tab').forEach(btn => {
      if (btn.getAttribute('data-tab') === tabId) {
        btn.classList.add('active');
      } else {
        btn.classList.remove('active');
      }
    });

    // Actualizar páneles
    document.querySelectorAll('.tab-pane').forEach(pane => {
      if (pane.id === tabId) {
        pane.classList.add('active');
      } else {
        pane.classList.remove('active');
      }
    });

    // Re-renderizar módulo activado para reflejar cambios frescos
    if (tabId === 'assembler') await this.assembler.init();
    if (tabId === 'library') await this.library.init();
    if (tabId === 'planner') await this.planner.init();
    if (tabId === 'settings') await this.settings.init();
    if (tabId === 'panel') await this.panel.init(this.auth.user);
  }
}

// Arrancar la aplicación al cargar el DOM
document.addEventListener('DOMContentLoaded', () => {
  const app = new App();
  app.init();
});
