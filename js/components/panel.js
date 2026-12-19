import { showToast, showConfirm } from '../utils/toast.js';

/**
 * PanelComponent:
 * - Vista Superadmin: alta, edición de límites (pacientes / imágenes por mes), pausa y baja de Nutricionistas.
 * - Vista Nutricionista: resumen de cupos del consultorio + alta, edición de tope individual, pausa y baja de Pacientes.
 */
export class PanelComponent {
  constructor(containerId = 'panel') {
    this.containerId = containerId;
    this.container = null;
    this.user = null;
    this.nutritionists = [];
    this.nutriSummary = null;
    this.loading = false;
  }

  _escapeHtml(str = '') {
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  async init(user = null) {
    this.container = document.getElementById(this.containerId);
    if (!this.container) return;

    this.user = user || (typeof window !== 'undefined' ? window.__ANTIRRECETARIO_USER__ : null);
    if (!this.user || !['superadmin', 'nutritionist'].includes(this.user.role)) {
      this.container.innerHTML = '';
      return;
    }

    await this.loadData();
    this.render();
    this.bindEvents();
  }

  async loadData() {
    if (typeof fetch === 'undefined') return;
    this.loading = true;
    try {
      if (this.user.role === 'superadmin') {
        const res = await fetch('/api/admin/nutritionists', { credentials: 'same-origin' });
        if (res.ok) {
          this.nutritionists = await res.json();
        }
      } else if (this.user.role === 'nutritionist') {
        const res = await fetch('/api/nutritionist/summary', { credentials: 'same-origin' });
        if (res.ok) {
          this.nutriSummary = await res.json();
        }
      }
    } catch (err) {
      console.warn('⚠️ [Panel]: Error cargando datos del panel:', err);
      showToast('No se pudieron cargar los datos del panel', 'warning');
    } finally {
      this.loading = false;
    }
  }

  _pct(used, limit) {
    if (!limit || limit <= 0) return used > 0 ? 100 : 0;
    return Math.min(100, Math.round((used / limit) * 100));
  }

  render() {
    if (!this.container || !this.user) return;
    if (this.user.role === 'superadmin') {
      this.container.innerHTML = this._renderSuperadminView();
    } else if (this.user.role === 'nutritionist') {
      this.container.innerHTML = this._renderNutritionistView();
    }
  }

  _renderSuperadminView() {
    const totalNutris = this.nutritionists.length;
    const activeNutris = this.nutritionists.filter(n => n.is_active).length;
    const totalPatients = this.nutritionists.reduce((acc, n) => acc + (n.active_patients || 0), 0);
    const totalImages = this.nutritionists.reduce((acc, n) => acc + (n.images_used_month || 0), 0);

    const rowsHtml = this.nutritionists.length === 0
      ? `<div class="panel-empty">Todavía no autorizaste ningún nutricionista. Cargá su correo de Google arriba para darle acceso.</div>`
      : this.nutritionists.map(n => {
          const patPct = this._pct(n.active_patients, n.max_patients);
          const imgPct = this._pct(n.images_used_month, n.max_images_per_month);
          return `
            <article class="panel-item-card ${n.is_active ? '' : 'is-paused'}" data-id="${this._escapeHtml(n.id)}">
              <div class="panel-item-top">
                <div class="panel-item-identity">
                  <div class="panel-item-name">
                    ${this._escapeHtml(n.nombre)}
                    <span class="panel-status-pill ${n.is_active ? 'active' : 'paused'}">${n.is_active ? 'Activo' : 'Pausado'}</span>
                    ${n.has_logged_in ? '<span class="panel-status-pill synced">Ingresó</span>' : '<span class="panel-status-pill pending">Sin ingreso</span>'}
                  </div>
                  <div class="panel-item-email">${this._escapeHtml(n.email)}</div>
                </div>
                <div class="panel-item-actions">
                  <button type="button" class="btn btn-secondary btn-sm" data-action="toggle-nutri" data-id="${this._escapeHtml(n.id)}" data-active="${n.is_active ? '1' : '0'}">
                    ${n.is_active ? 'Pausar' : 'Activar'}
                  </button>
                  <button type="button" class="btn btn-secondary btn-sm btn-danger-outline" data-action="delete-nutri" data-id="${this._escapeHtml(n.id)}" data-email="${this._escapeHtml(n.email)}">
                    Eliminar
                  </button>
                </div>
              </div>

              <div class="panel-quotas-grid">
                <div class="panel-quota-box">
                  <div class="panel-quota-head">
                    <span>Pacientes activos</span>
                    <strong>${n.active_patients} / ${n.max_patients}</strong>
                  </div>
                  <div class="panel-progress"><span style="width:${patPct}%"></span></div>
                </div>
                <div class="panel-quota-box">
                  <div class="panel-quota-head">
                    <span>Imágenes IA (mes)</span>
                    <strong>${n.images_used_month} / ${n.max_images_per_month}</strong>
                  </div>
                  <div class="panel-progress"><span style="width:${imgPct}%"></span></div>
                </div>
              </div>

              <form class="panel-inline-limits" data-form="update-nutri" data-id="${this._escapeHtml(n.id)}">
                <label>
                  <span>Límite pacientes</span>
                  <input type="number" name="max_patients" min="0" max="5000" value="${n.max_patients}" required />
                </label>
                <label>
                  <span>Imágenes / mes</span>
                  <input type="number" name="max_images_per_month" min="0" max="50000" value="${n.max_images_per_month}" required />
                </label>
                <button type="submit" class="btn btn-primary btn-sm">Guardar cupos</button>
              </form>
            </article>
          `;
        }).join('');

    return `
      <div class="panel-wrapper">
        <div class="panel-header">
          <div>
            <h2>Panel de Administración</h2>
            <p>Autorizá nutricionistas por correo de Google y definí su cupo máximo de pacientes e imágenes mensuales con IA.</p>
          </div>
        </div>

        <div class="panel-stats-grid">
          <div class="panel-stat-card">
            <span class="panel-stat-label">Nutricionistas activos</span>
            <strong class="panel-stat-value">${activeNutris} / ${totalNutris}</strong>
          </div>
          <div class="panel-stat-card">
            <span class="panel-stat-label">Pacientes habilitados</span>
            <strong class="panel-stat-value">${totalPatients}</strong>
          </div>
          <div class="panel-stat-card">
            <span class="panel-stat-label">Imágenes IA este mes</span>
            <strong class="panel-stat-value">${totalImages}</strong>
          </div>
        </div>

        <section class="panel-card">
          <h3>Autorizar nuevo nutricionista</h3>
          <form id="formCreateNutritionist" class="panel-form-grid">
            <label>
              <span>Correo de Google *</span>
              <input type="email" name="email" placeholder="nutricionista@gmail.com" required />
            </label>
            <label>
              <span>Nombre</span>
              <input type="text" name="nombre" placeholder="Ej: Lic. Laura Gómez" />
            </label>
            <label>
              <span>Límite de pacientes</span>
              <input type="number" name="max_patients" min="0" max="5000" value="15" required />
            </label>
            <label>
              <span>Bolsa imágenes / mes</span>
              <input type="number" name="max_images_per_month" min="0" max="50000" value="60" required />
            </label>
            <div class="panel-form-submit">
              <button type="submit" class="btn btn-primary">Autorizar nutricionista</button>
            </div>
          </form>
        </section>

        <section class="panel-list-section">
          <h3>Nutricionistas registrados (${totalNutris})</h3>
          <div class="panel-items-list">${rowsHtml}</div>
        </section>
      </div>
    `;
  }

  _renderNutritionistView() {
    const s = this.nutriSummary || {
      month_key: '',
      max_patients: 0,
      active_patients: 0,
      total_patients: 0,
      max_images_per_month: 0,
      images_used_month: 0,
      images_remaining_month: 0,
      patients: []
    };

    const patPct = this._pct(s.active_patients, s.max_patients);
    const imgPct = this._pct(s.images_used_month, s.max_images_per_month);
    const canAddMore = s.active_patients < s.max_patients;

    const rowsHtml = s.patients.length === 0
      ? `<div class="panel-empty">Todavía no autorizaste pacientes. Cargá su correo de Google arriba para darles acceso.</div>`
      : s.patients.map(p => {
          const capLabel = p.max_images_per_month > 0
            ? `${p.images_used_month} / ${p.max_images_per_month} (tope propio)`
            : `${p.images_used_month} usadas (bolsa compartida)`;
          return `
            <article class="panel-item-card ${p.is_active ? '' : 'is-paused'}" data-id="${this._escapeHtml(p.id)}">
              <div class="panel-item-top">
                <div class="panel-item-identity">
                  <div class="panel-item-name">
                    ${this._escapeHtml(p.nombre)}
                    <span class="panel-status-pill ${p.is_active ? 'active' : 'paused'}">${p.is_active ? 'Activo' : 'Pausado'}</span>
                    ${p.has_logged_in ? '<span class="panel-status-pill synced">Ingresó</span>' : '<span class="panel-status-pill pending">Sin ingreso</span>'}
                  </div>
                  <div class="panel-item-email">${this._escapeHtml(p.email)} · Imágenes mes: <strong>${capLabel}</strong></div>
                </div>
                <div class="panel-item-actions">
                  <button type="button" class="btn btn-secondary btn-sm" data-action="toggle-patient" data-id="${this._escapeHtml(p.id)}" data-active="${p.is_active ? '1' : '0'}">
                    ${p.is_active ? 'Pausar' : 'Activar'}
                  </button>
                  <button type="button" class="btn btn-secondary btn-sm btn-danger-outline" data-action="delete-patient" data-id="${this._escapeHtml(p.id)}" data-email="${this._escapeHtml(p.email)}">
                    Eliminar
                  </button>
                </div>
              </div>

              <form class="panel-inline-limits" data-form="update-patient" data-id="${this._escapeHtml(p.id)}">
                <label>
                  <span>Tope mensual de imágenes (0 = bolsa compartida)</span>
                  <input type="number" name="max_images_per_month" min="0" max="5000" value="${p.max_images_per_month}" required />
                </label>
                <button type="submit" class="btn btn-primary btn-sm">Guardar tope</button>
              </form>
            </article>
          `;
        }).join('');

    return `
      <div class="panel-wrapper">
        <div class="panel-header">
          <div>
            <h2>Mis Pacientes y Cupos</h2>
            <p>Habilitá el acceso de tus pacientes con su correo de Google y controlá el consumo mensual de fotos IA (${this._escapeHtml(s.month_key)}).</p>
          </div>
        </div>

        <div class="panel-stats-grid">
          <div class="panel-stat-card">
            <span class="panel-stat-label">Pacientes activos</span>
            <strong class="panel-stat-value">${s.active_patients} / ${s.max_patients}</strong>
            <div class="panel-progress"><span style="width:${patPct}%"></span></div>
          </div>
          <div class="panel-stat-card">
            <span class="panel-stat-label">Imágenes IA del consultorio (mes)</span>
            <strong class="panel-stat-value">${s.images_used_month} / ${s.max_images_per_month}</strong>
            <div class="panel-progress"><span style="width:${imgPct}%"></span></div>
          </div>
          <div class="panel-stat-card">
            <span class="panel-stat-label">Imágenes disponibles este mes</span>
            <strong class="panel-stat-value">${s.images_remaining_month}</strong>
          </div>
        </div>

        <section class="panel-card">
          <h3>Autorizar nuevo paciente</h3>
          ${!canAddMore ? `<p class="panel-limit-warning">Alcanzaste tu límite de ${s.max_patients} pacientes activos. Pausá o eliminá alguno para habilitar uno nuevo.</p>` : ''}
          <form id="formCreatePatient" class="panel-form-grid">
            <label>
              <span>Correo de Google del paciente *</span>
              <input type="email" name="email" placeholder="paciente@gmail.com" ${canAddMore ? '' : 'disabled'} required />
            </label>
            <label>
              <span>Nombre</span>
              <input type="text" name="nombre" placeholder="Ej: Juan Pérez" ${canAddMore ? '' : 'disabled'} />
            </label>
            <label>
              <span>Tope imágenes / mes (0 = libre de tu bolsa)</span>
              <input type="number" name="max_images_per_month" min="0" max="5000" value="0" ${canAddMore ? '' : 'disabled'} required />
            </label>
            <div class="panel-form-submit">
              <button type="submit" class="btn btn-primary" ${canAddMore ? '' : 'disabled'}>Autorizar paciente</button>
            </div>
          </form>
        </section>

        <section class="panel-list-section">
          <h3>Pacientes registrados (${s.total_patients})</h3>
          <div class="panel-items-list">${rowsHtml}</div>
        </section>
      </div>
    `;
  }

  bindEvents() {
    if (!this.container) return;

    // Superadmin: crear nutricionista
    const formNutri = this.container.querySelector('#formCreateNutritionist');
    if (formNutri) {
      formNutri.addEventListener('submit', async (e) => {
        e.preventDefault();
        const fd = new FormData(formNutri);
        const body = {
          email: String(fd.get('email') || '').trim(),
          nombre: String(fd.get('nombre') || '').trim(),
          max_patients: parseInt(fd.get('max_patients'), 10) || 0,
          max_images_per_month: parseInt(fd.get('max_images_per_month'), 10) || 0,
        };
        const res = await fetch('/api/admin/nutritionists', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          credentials: 'same-origin',
          body: JSON.stringify(body),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
          showToast(data.detail || 'No se pudo autorizar el nutricionista', 'error');
          return;
        }
        showToast(`Nutricionista ${data.email} autorizado`, 'success');
        await this.init(this.user);
      });
    }

    // Superadmin: actualizar límites nutricionista
    this.container.querySelectorAll('form[data-form="update-nutri"]').forEach((form) => {
      form.addEventListener('submit', async (e) => {
        e.preventDefault();
        const id = form.getAttribute('data-id');
        const fd = new FormData(form);
        const body = {
          max_patients: parseInt(fd.get('max_patients'), 10) || 0,
          max_images_per_month: parseInt(fd.get('max_images_per_month'), 10) || 0,
        };
        const res = await fetch(`/api/admin/nutritionists/${id}`, {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          credentials: 'same-origin',
          body: JSON.stringify(body),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
          showToast(data.detail || 'No se pudieron actualizar los cupos', 'error');
          return;
        }
        showToast('Cupos actualizados', 'success');
        await this.init(this.user);
      });
    });

    // Superadmin: pausar / activar nutricionista
    this.container.querySelectorAll('button[data-action="toggle-nutri"]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const id = btn.getAttribute('data-id');
        const isActive = btn.getAttribute('data-active') === '1';
        const res = await fetch(`/api/admin/nutritionists/${id}`, {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          credentials: 'same-origin',
          body: JSON.stringify({ is_active: !isActive }),
        });
        if (!res.ok) {
          const data = await res.json().catch(() => ({}));
          showToast(data.detail || 'Error al cambiar estado', 'error');
          return;
        }
        showToast(isActive ? 'Nutricionista pausado' : 'Nutricionista activado', 'info');
        await this.init(this.user);
      });
    });

    // Superadmin: eliminar nutricionista
    this.container.querySelectorAll('button[data-action="delete-nutri"]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const id = btn.getAttribute('data-id');
        const email = btn.getAttribute('data-email');
        const ok = await showConfirm(`¿Eliminar al nutricionista ${email} y las autorizaciones de sus pacientes?`);
        if (!ok) return;
        const res = await fetch(`/api/admin/nutritionists/${id}`, {
          method: 'DELETE',
          credentials: 'same-origin',
        });
        if (!res.ok) {
          showToast('No se pudo eliminar el nutricionista', 'error');
          return;
        }
        showToast('Nutricionista eliminado', 'info');
        await this.init(this.user);
      });
    });

    // Nutricionista: crear paciente
    const formPat = this.container.querySelector('#formCreatePatient');
    if (formPat) {
      formPat.addEventListener('submit', async (e) => {
        e.preventDefault();
        const fd = new FormData(formPat);
        const body = {
          email: String(fd.get('email') || '').trim(),
          nombre: String(fd.get('nombre') || '').trim(),
          max_images_per_month: parseInt(fd.get('max_images_per_month'), 10) || 0,
        };
        const res = await fetch('/api/nutritionist/patients', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          credentials: 'same-origin',
          body: JSON.stringify(body),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
          showToast(data.detail || 'No se pudo autorizar el paciente', 'error');
          return;
        }
        showToast(`Paciente ${data.email} autorizado`, 'success');
        await this.init(this.user);
      });
    }

    // Nutricionista: actualizar tope de paciente
    this.container.querySelectorAll('form[data-form="update-patient"]').forEach((form) => {
      form.addEventListener('submit', async (e) => {
        e.preventDefault();
        const id = form.getAttribute('data-id');
        const fd = new FormData(form);
        const body = {
          max_images_per_month: parseInt(fd.get('max_images_per_month'), 10) || 0,
        };
        const res = await fetch(`/api/nutritionist/patients/${id}`, {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          credentials: 'same-origin',
          body: JSON.stringify(body),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
          showToast(data.detail || 'No se pudo actualizar el tope', 'error');
          return;
        }
        showToast('Tope mensual actualizado', 'success');
        await this.init(this.user);
      });
    });

    // Nutricionista: pausar / activar paciente
    this.container.querySelectorAll('button[data-action="toggle-patient"]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const id = btn.getAttribute('data-id');
        const isActive = btn.getAttribute('data-active') === '1';
        const res = await fetch(`/api/nutritionist/patients/${id}`, {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          credentials: 'same-origin',
          body: JSON.stringify({ is_active: !isActive }),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
          showToast(data.detail || 'No se pudo cambiar el estado del paciente', 'error');
          return;
        }
        showToast(isActive ? 'Paciente pausado' : 'Paciente reactivado', 'info');
        await this.init(this.user);
      });
    });

    // Nutricionista: eliminar paciente
    this.container.querySelectorAll('button[data-action="delete-patient"]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const id = btn.getAttribute('data-id');
        const email = btn.getAttribute('data-email');
        const ok = await showConfirm(`¿Revocar el acceso del paciente ${email}?`);
        if (!ok) return;
        const res = await fetch(`/api/nutritionist/patients/${id}`, {
          method: 'DELETE',
          credentials: 'same-origin',
        });
        if (!res.ok) {
          showToast('No se pudo eliminar el paciente', 'error');
          return;
        }
        showToast('Paciente eliminado', 'info');
        await this.init(this.user);
      });
    });
  }
}
