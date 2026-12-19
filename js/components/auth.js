import { showToast } from '../utils/toast.js';

/**
 * AuthComponent: Gestiona el inicio de sesión con Google (Google Identity Services),
 * el estado de sesión en la cabecera y la pantalla de acceso obligatorio (Login Gate) en /app.
 */
export class AuthComponent {
  constructor(containerId = 'auth-container', options = {}) {
    this.containerId = containerId;
    this.requireAuth = options.requireAuth !== false;
    this.onAuthenticated = typeof options.onAuthenticated === 'function' ? options.onAuthenticated : null;
    this.onLoggedOut = typeof options.onLoggedOut === 'function' ? options.onLoggedOut : null;

    this.googleClientId = '';
    this.enabled = false;
    this.user = null;
    this._gsiInitialized = false;
    this._unauthorizedListenerBound = false;
  }

  isAuthorized() {
    if (!this.requireAuth || !this.enabled) return true;
    return Boolean(this.user && this.user.authorized);
  }

  _syncGlobalUser() {
    if (typeof window !== 'undefined') {
      window.__ANTIRRECETARIO_USER__ = this.user;
    }
  }

  async init() {
    if (typeof window === 'undefined' || typeof fetch === 'undefined') return;

    this._bindGlobalUnauthorizedListener();

    try {
      const [cfgRes, meRes] = await Promise.all([
        fetch('/api/auth/config', { credentials: 'same-origin' }),
        fetch('/api/auth/me', { credentials: 'same-origin' })
      ]);

      if (cfgRes.ok) {
        const cfg = await cfgRes.json();
        this.googleClientId = cfg.google_client_id || '';
        this.enabled = Boolean(cfg.enabled && this.googleClientId);
      }

      if (meRes.ok) {
        const me = await meRes.json();
        this.user = me.authenticated ? me.user : null;
      }
    } catch (err) {
      console.warn('⚠️ [Auth]: No se pudo consultar el estado de sesión:', err);
    }

    this._syncGlobalUser();
    this.render();
    this.syncGateVisibility();
  }

  _bindGlobalUnauthorizedListener() {
    if (this._unauthorizedListenerBound || typeof window === 'undefined') return;
    this._unauthorizedListenerBound = true;
    window.addEventListener('auth:unauthorized', () => {
      this.user = null;
      this._syncGlobalUser();
      this.render();
      this.syncGateVisibility();
    });
  }

  _escapeHtml(str = '') {
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  _getInitials(name = '', email = '') {
    const base = (name || email || 'U').trim();
    const parts = base.split(/\s+/).filter(Boolean);
    if (parts.length >= 2) {
      return (parts[0][0] + parts[1][0]).toUpperCase();
    }
    return base.slice(0, 1).toUpperCase();
  }

  syncGateVisibility() {
    if (typeof document === 'undefined') return;
    const appShell = document.querySelector('.app-shell');

    if (!this.isAuthorized()) {
      if (appShell) appShell.hidden = true;
      this.showLoginGate();
    } else {
      this.hideLoginGate();
      if (appShell) appShell.hidden = false;
    }
  }

  showLoginGate() {
    let gate = document.getElementById('authGateOverlay');
    if (!gate) {
      gate = document.createElement('div');
      gate.id = 'authGateOverlay';
      gate.className = 'auth-gate-overlay';
      gate.setAttribute('role', 'dialog');
      gate.setAttribute('aria-modal', 'true');
      gate.setAttribute('aria-labelledby', 'authGateTitle');
      document.body.appendChild(gate);
    }

    const isPendingOrPaused = Boolean(this.user && !this.user.authorized);

    if (isPendingOrPaused) {
      const isPaused = this.user.reason === 'account_paused' || this.user.reason === 'nutritionist_paused';
      const titleText = isPaused ? 'Tu cuenta está pausada' : 'Cuenta pendiente de habilitación';
      const descText = this.user.reason === 'nutritionist_paused'
        ? 'El consultorio de tu nutricionista está pausado temporalmente. Contactalo para restablecer tu acceso.'
        : isPaused
          ? 'Tu acceso a Antirrecetario fue pausado temporalmente. Consultá con tu nutricionista o el administrador.'
          : 'El acceso a Antirrecetario es por invitación. Pedile a tu nutricionista o al administrador que habilite este correo:';

      gate.innerHTML = `
        <div class="auth-gate-card">
          <div class="auth-gate-brand">
            <svg width="44" height="44" viewBox="0 0 140 140" fill="none" aria-hidden="true">
              <circle cx="70" cy="70" r="64" fill="#ffffff" stroke="#1c1917" stroke-width="6"/>
              <path d="M 64 20 A 46 46 0 0 0 24 60 L 64 60 Z" fill="#1c1917"/>
              <path d="M 76 60 L 116 60 A 46 46 0 0 0 76 20 Z" fill="#1c1917"/>
              <path d="M 24 76 A 46 46 0 0 0 64 116 L 64 76 Z" fill="#1c1917"/>
              <path d="M 76 76 L 76 116 A 46 46 0 0 0 116 76 Z" fill="#1c1917"/>
            </svg>
            <span class="auth-gate-brand-name">Antirrecetario</span>
          </div>
          <h2 id="authGateTitle" class="auth-gate-title">${titleText}</h2>
          <p class="auth-gate-desc">${descText}</p>
          <div class="auth-pending-email">${this._escapeHtml(this.user.email)}</div>
          <div class="auth-pending-actions">
            <button type="button" id="btnRetryAccess" class="btn btn-primary btn-sm">Ya me habilitaron · Reintentar</button>
            <button type="button" id="btnPendingLogout" class="btn btn-secondary btn-sm">Cambiar de cuenta</button>
          </div>
          <div class="auth-gate-links">
            <a href="/">Volver al inicio</a>
            <span aria-hidden="true">·</span>
            <a href="/privacidad" target="_blank" rel="noopener noreferrer">Política de privacidad</a>
          </div>
        </div>
      `;

      const btnRetry = gate.querySelector('#btnRetryAccess');
      if (btnRetry) {
        btnRetry.addEventListener('click', async () => {
          await this.init();
          if (this.isAuthorized() && this.onAuthenticated) {
            await this.onAuthenticated(this.user);
          }
        });
      }
      const btnLogout = gate.querySelector('#btnPendingLogout');
      if (btnLogout) {
        btnLogout.addEventListener('click', () => this.logout());
      }
      gate.hidden = false;
      return;
    }

    gate.innerHTML = `
      <div class="auth-gate-card">
        <div class="auth-gate-brand">
          <svg width="44" height="44" viewBox="0 0 140 140" fill="none" aria-hidden="true">
            <circle cx="70" cy="70" r="64" fill="#ffffff" stroke="#1c1917" stroke-width="6"/>
            <path d="M 64 20 A 46 46 0 0 0 24 60 L 64 60 Z" fill="#1c1917"/>
            <path d="M 76 60 L 116 60 A 46 46 0 0 0 76 20 Z" fill="#1c1917"/>
            <path d="M 24 76 A 46 46 0 0 0 64 116 L 64 76 Z" fill="#1c1917"/>
            <path d="M 76 76 L 76 116 A 46 46 0 0 0 116 76 Z" fill="#1c1917"/>
          </svg>
          <span class="auth-gate-brand-name">Antirrecetario</span>
        </div>
        <h2 id="authGateTitle" class="auth-gate-title">Iniciá sesión para entrar</h2>
        <p class="auth-gate-desc">
          Accedé con tu cuenta de Google habilitada para armar tus platos y gestionar tus recetas.
        </p>
        <div id="googleGateSignInSlot" class="google-signin-slot">
          <span class="auth-loading-text">Cargando botón de Google...</span>
        </div>
        <div class="auth-gate-links">
          <a href="/">Volver al inicio</a>
          <span aria-hidden="true">·</span>
          <a href="/privacidad" target="_blank" rel="noopener noreferrer">Política de privacidad</a>
        </div>
      </div>
    `;

    gate.hidden = false;
    this._renderGoogleButtonWithRetry('googleGateSignInSlot');
  }

  hideLoginGate() {
    const gate = document.getElementById('authGateOverlay');
    if (gate) gate.hidden = true;
  }

  render() {
    const container = document.getElementById(this.containerId);
    if (!container) return;

    if (!this.enabled && !this.user) {
      container.innerHTML = '';
      return;
    }

    if (this.user) {
      const firstName = this._escapeHtml((this.user.nombre || this.user.email || 'Cuenta').split(' ')[0]);
      const initials = this._escapeHtml(this._getInitials(this.user.nombre, this.user.email));
      const avatarHtml = this.user.avatar_url
        ? `<img src="${this._escapeHtml(this.user.avatar_url)}" alt="${firstName}" class="auth-avatar-img" referrerpolicy="no-referrer" onerror="this.style.display='none';this.nextElementSibling.style.display='grid';"><span class="auth-avatar-fallback" style="display:none;">${initials}</span>`
        : `<span class="auth-avatar-fallback">${initials}</span>`;

      container.innerHTML = `
        <button type="button" id="btnAuthAccount" class="btn-auth-user" aria-label="Cuenta de ${firstName}" title="${this._escapeHtml(this.user.email)}">
          <span class="auth-avatar-wrap">${avatarHtml}</span>
          <span class="auth-user-name">${firstName}</span>
        </button>
      `;

      const btnAccount = container.querySelector('#btnAuthAccount');
      if (btnAccount) {
        btnAccount.addEventListener('click', () => this.openAccountModal());
      }
      return;
    }

    container.innerHTML = `
      <button type="button" id="btnAuthLogin" class="btn-auth-login" aria-label="Iniciar sesión con Google" title="Iniciar sesión con Google">
        <span class="auth-google-icon" aria-hidden="true">
          <svg width="16" height="16" viewBox="0 0 24 24">
            <path fill="#4285F4" d="M23.49 12.27c0-.79-.07-1.54-.19-2.27H12v4.51h6.47c-.29 1.48-1.14 2.73-2.4 3.58v3h3.86c2.26-2.09 3.56-5.17 3.56-8.82z"/>
            <path fill="#34A853" d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.86-3c-1.08.72-2.45 1.16-4.07 1.16-3.13 0-5.78-2.11-6.73-4.96H1.29v3.09C3.26 21.3 7.31 24 12 24z"/>
            <path fill="#FBBC05" d="M5.27 14.29c-.25-.72-.38-1.49-.38-2.29s.14-1.57.38-2.29V6.62H1.29C.47 8.24 0 10.06 0 12s.47 3.76 1.29 5.38l3.98-3.09z"/>
            <path fill="#EA4335" d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.31 0 3.26 2.7 1.29 6.62l3.98 3.09c.95-2.85 3.6-4.96 6.73-4.96z"/>
          </svg>
        </span>
        <span class="auth-btn-text">Entrar</span>
      </button>
    `;

    const btnLogin = container.querySelector('#btnAuthLogin');
    if (btnLogin) {
      btnLogin.addEventListener('click', () => this.openLoginModal());
    }
  }

  _bindDialogBackdropFallback(modal) {
    if (typeof HTMLDialogElement !== 'undefined' && !('closedBy' in HTMLDialogElement.prototype)) {
      modal.addEventListener('click', (event) => {
        if (event.target !== modal) return;
        const rect = modal.getBoundingClientRect();
        const isDialogContent = (
          rect.top <= event.clientY &&
          event.clientY <= rect.top + rect.height &&
          rect.left <= event.clientX &&
          event.clientX <= rect.left + rect.width
        );
        if (!isDialogContent) modal.close();
      });
    }
  }

  openLoginModal() {
    let modal = document.getElementById('modalGoogleAuth');
    if (!modal) {
      modal = document.createElement('dialog');
      modal.id = 'modalGoogleAuth';
      modal.setAttribute('closedby', 'any');
      modal.setAttribute('aria-labelledby', 'googleAuthModalTitle');
      modal.className = 'auth-modal';
      modal.innerHTML = `
        <div class="modal-dialog-inner auth-modal-inner">
          <div class="modal-dialog-header">
            <div class="modal-dialog-title" id="googleAuthModalTitle">
              <span>Iniciar sesión</span>
            </div>
            <button type="button" class="modal-dialog-close" id="btnCloseGoogleAuth" aria-label="Cerrar">&times;</button>
          </div>
          <p class="auth-modal-desc">Ingresá con tu cuenta de Google para identificar tu sesión en Antirrecetario.</p>
          <div id="googleSignInButtonSlot" class="google-signin-slot">
            <span class="auth-loading-text">Cargando botón de Google...</span>
          </div>
          <p class="auth-privacy-note">
            Solo usamos tu nombre, correo y foto de perfil. <a href="/privacidad" target="_blank" rel="noopener noreferrer">Política de privacidad</a>.
          </p>
        </div>
      `;
      document.body.appendChild(modal);

      modal.querySelector('#btnCloseGoogleAuth').addEventListener('click', () => modal.close());
      this._bindDialogBackdropFallback(modal);
    }

    if (typeof modal.showModal === 'function' && !modal.open) {
      modal.showModal();
    }

    this._renderGoogleButtonWithRetry('googleSignInButtonSlot');
  }

  _renderGoogleButtonWithRetry(slotId = 'googleSignInButtonSlot', attempt = 0) {
    const slot = document.getElementById(slotId);
    if (!slot) return;

    const gsi = window.google?.accounts?.id;
    if (!gsi) {
      if (attempt < 25) {
        setTimeout(() => this._renderGoogleButtonWithRetry(slotId, attempt + 1), 150);
      } else {
        slot.innerHTML = '<p class="auth-error-text">No se pudo cargar Google Sign-In. Verificá tu conexión o desactivá bloqueadores de scripts.</p>';
      }
      return;
    }

    if (!this._gsiInitialized) {
      gsi.initialize({
        client_id: this.googleClientId,
        callback: (response) => this._handleGoogleCredential(response),
        ux_mode: 'popup'
      });
      this._gsiInitialized = true;
    }

    slot.innerHTML = '';
    gsi.renderButton(slot, {
      theme: 'outline',
      size: 'large',
      type: 'standard',
      shape: 'pill',
      text: 'continue_with',
      logo_alignment: 'left',
      locale: 'es'
    });
  }

  async _handleGoogleCredential(response) {
    const credential = response?.credential;
    if (!credential) {
      showToast('Google no devolvió una credencial válida', 'warning');
      return;
    }

    try {
      const res = await fetch('/api/auth/google', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'same-origin',
        body: JSON.stringify({ credential })
      });

      const data = await res.json().catch(() => ({}));
      if (!res.ok || !data.ok) {
        showToast(data.detail || 'No se pudo iniciar sesión con Google', 'error');
        return;
      }

      this.user = data.user;
      this._syncGlobalUser();
      const modal = document.getElementById('modalGoogleAuth');
      if (modal && modal.open) modal.close();

      this.render();
      this.syncGateVisibility();

      if (this.isAuthorized()) {
        if (this.onAuthenticated) {
          await this.onAuthenticated(this.user);
        }
        const firstName = (this.user.nombre || this.user.email || '').split(' ')[0];
        showToast(`Sesión iniciada como ${firstName}`, 'success');
      } else {
        showToast('Tu cuenta aún no está habilitada', 'warning');
      }
    } catch (err) {
      console.error('❌ [Auth]: Error al autenticar con backend:', err);
      showToast('Error de conexión al iniciar sesión', 'error');
    }
  }

  openAccountModal() {
    if (!this.user) return;

    let modal = document.getElementById('modalUserAccount');
    if (!modal) {
      modal = document.createElement('dialog');
      modal.id = 'modalUserAccount';
      modal.setAttribute('closedby', 'any');
      modal.setAttribute('aria-labelledby', 'accountModalTitle');
      modal.className = 'auth-modal';
      document.body.appendChild(modal);
      this._bindDialogBackdropFallback(modal);
    }

    const initials = this._escapeHtml(this._getInitials(this.user.nombre, this.user.email));
    const avatarHtml = this.user.avatar_url
      ? `<img src="${this._escapeHtml(this.user.avatar_url)}" alt="${this._escapeHtml(this.user.nombre)}" class="auth-account-avatar-img" referrerpolicy="no-referrer" onerror="this.style.display='none';this.nextElementSibling.style.display='grid';"><span class="auth-account-avatar-fallback" style="display:none;">${initials}</span>`
      : `<span class="auth-account-avatar-fallback">${initials}</span>`;

    modal.innerHTML = `
      <div class="modal-dialog-inner auth-modal-inner">
        <div class="modal-dialog-header">
          <div class="modal-dialog-title" id="accountModalTitle">
            <span>Tu cuenta</span>
          </div>
          <button type="button" class="modal-dialog-close" id="btnCloseAccountModal" aria-label="Cerrar">&times;</button>
        </div>
        <div class="auth-account-profile">
          <div class="auth-account-avatar">${avatarHtml}</div>
          <div class="auth-account-info">
            <div class="auth-account-name">${this._escapeHtml(this.user.nombre)}</div>
            <div class="auth-account-email">${this._escapeHtml(this.user.email)}</div>
          </div>
        </div>
        <div class="auth-account-actions">
          <button type="button" id="btnAuthLogout" class="btn btn-secondary btn-sm">Cerrar sesión</button>
        </div>
      </div>
    `;

    modal.querySelector('#btnCloseAccountModal').addEventListener('click', () => modal.close());
    modal.querySelector('#btnAuthLogout').addEventListener('click', () => this.logout());

    if (typeof modal.showModal === 'function' && !modal.open) {
      modal.showModal();
    }
  }

  async logout() {
    try {
      await fetch('/api/auth/logout', {
        method: 'POST',
        credentials: 'same-origin'
      });
    } catch (err) {
      console.warn('⚠️ [Auth]: Error al cerrar sesión:', err);
    }

    try {
      window.google?.accounts?.id?.disableAutoSelect();
    } catch (_) {}

    this.user = null;
    this._syncGlobalUser();
    const modal = document.getElementById('modalUserAccount');
    if (modal && modal.open) modal.close();

    this.render();
    this.syncGateVisibility();

    if (this.onLoggedOut) {
      this.onLoggedOut();
    }

    showToast('Sesión cerrada', 'info');
  }
}
