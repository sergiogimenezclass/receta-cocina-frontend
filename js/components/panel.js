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
    this.generatedPhotos = [];
    this.pendingPhotosCount = 0;
    this.alerts = [];
    this.openAlertsCount = 0;
    this.externalAlertChannel = false;
    this.adminSubTab = 'nutritionists'; // 'nutritionists' | 'photos' | 'alerts'
    this.photoStatusFilter = 'pending'; // 'pending' | 'approved' | 'rejected'
    this.alertStatusFilter = 'open'; // 'open' | 'resolved'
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
        const [nutRes, photosRes, pendingRes, alertsRes] = await Promise.all([
          fetch('/api/admin/nutritionists', { credentials: 'same-origin' }),
          fetch(`/api/admin/generated-images?status=${this.photoStatusFilter}`, { credentials: 'same-origin' }),
          fetch('/api/admin/generated-images?status=pending', { credentials: 'same-origin' }),
          fetch(`/api/admin/alerts?status=${this.alertStatusFilter}`, { credentials: 'same-origin' }),
        ]);
        if (nutRes.ok) {
          this.nutritionists = await nutRes.json();
        }
        if (photosRes.ok) {
          this.generatedPhotos = await photosRes.json();
        }
        if (pendingRes.ok) {
          const pendingList = await pendingRes.json();
          this.pendingPhotosCount = Array.isArray(pendingList) ? pendingList.length : 0;
        }
        if (alertsRes.ok) {
          const alertData = await alertsRes.json();
          this.alerts = Array.isArray(alertData.alerts) ? alertData.alerts : [];
          this.openAlertsCount = Number(alertData.open_count || 0);
          this.externalAlertChannel = Boolean(alertData.external_channel_configured);
          if (typeof window !== 'undefined') {
            window.dispatchEvent(new CustomEvent('admin:alerts-updated', {
              detail: { openCount: this.openAlertsCount },
            }));
          }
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
            <p>Gestioná nutricionistas, cupos mensuales y revisá las fotos generadas con IA antes de incorporarlas al catálogo.</p>
          </div>
          <div class="panel-subtabs" role="tablist">
            <button type="button" class="panel-subtab ${this.adminSubTab === 'nutritionists' ? 'active' : ''}" data-admin-subtab="nutritionists">
              Nutricionistas (${totalNutris})
            </button>
            <button type="button" class="panel-subtab ${this.adminSubTab === 'photos' ? 'active' : ''}" data-admin-subtab="photos">
              Fotos IA ${this.pendingPhotosCount > 0 ? `<span class="panel-count-badge">${this.pendingPhotosCount}</span>` : ''}
            </button>
            <button type="button" class="panel-subtab ${this.adminSubTab === 'alerts' ? 'active' : ''}" data-admin-subtab="alerts">
              Alertas ${this.openAlertsCount > 0 ? `<span class="panel-count-badge is-danger">${this.openAlertsCount}</span>` : ''}
            </button>
          </div>
        </div>

        ${this.openAlertsCount > 0 && this.adminSubTab !== 'alerts' ? `
          <div class="panel-alert-banner" role="alert">
            <div>
              <strong>Tenés ${this.openAlertsCount} alerta(s) activa(s) de generación de imágenes.</strong>
              <span>Revisá si falló un proveedor o se activó el respaldo automático.</span>
            </div>
            <button type="button" class="btn btn-secondary btn-sm" data-admin-subtab="alerts">Ver alertas</button>
          </div>
        ` : ''}

        ${this.adminSubTab === 'photos'
          ? this._renderPhotoCurationSection()
          : this.adminSubTab === 'alerts'
            ? this._renderAlertsSection()
            : `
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
        `}
      </div>
    `;
  }

  _renderAlertsSection() {
    const formatDate = (iso = '') => {
      if (!iso) return '';
      try {
        return new Date(iso).toLocaleString('es-AR', {
          day: '2-digit', month: '2-digit', year: 'numeric',
          hour: '2-digit', minute: '2-digit',
        });
      } catch {
        return iso;
      }
    };

    const filterButtons = [
      { key: 'open', label: `Activas (${this.openAlertsCount})` },
      { key: 'resolved', label: 'Resueltas' },
    ].map(f => `
      <button type="button" class="panel-filter-pill ${this.alertStatusFilter === f.key ? 'active' : ''}" data-alert-filter="${f.key}">
        ${f.label}
      </button>
    `).join('');

    const cardsHtml = this.alerts.length === 0
      ? `<div class="panel-empty">${this.alertStatusFilter === 'open' ? 'No hay alertas activas. La generación de fotos funciona sin incidentes.' : 'Todavía no hay alertas resueltas.'}</div>`
      : this.alerts.map(a => {
          const sevClass = a.severity === 'error' ? 'paused' : (a.severity === 'warning' ? 'pending' : 'synced');
          const sevLabel = a.severity === 'error' ? 'Error' : (a.severity === 'warning' ? 'Fallback' : 'Info');
          return `
            <article class="panel-item-card alert-card is-${this._escapeHtml(a.severity)}" data-alert-id="${this._escapeHtml(a.id)}">
              <div class="panel-item-top">
                <div class="panel-item-identity">
                  <div class="panel-item-name">
                    <span class="panel-status-pill ${sevClass}">${sevLabel}</span>
                    <span>${this._escapeHtml(a.title)}</span>
                    ${a.notified_externally ? '<span class="panel-status-pill active">Aviso externo enviado</span>' : ''}
                  </div>
                  <div class="panel-item-email">
                    ${this._escapeHtml(formatDate(a.created_at))}
                    ${a.user_email ? ` · Usuario: <strong>${this._escapeHtml(a.user_email)}</strong>` : ''}
                    ${a.plate_name ? ` · Plato: ${this._escapeHtml(a.plate_name)}` : ''}
                  </div>
                </div>
                ${!a.resolved ? `
                  <div class="panel-item-actions">
                    <button type="button" class="btn btn-secondary btn-sm" data-action="resolve-alert" data-id="${this._escapeHtml(a.id)}">
                      Marcar resuelta
                    </button>
                  </div>
                ` : ''}
              </div>
              <div class="alert-error-box">${this._escapeHtml(a.message)}</div>
            </article>
          `;
        }).join('');

    return `
      <div class="curation-toolbar">
        <div class="panel-filter-group">${filterButtons}</div>
        <div class="curation-toolbar-actions">
          ${this.openAlertsCount > 0 ? `<button type="button" id="btnResolveAllAlerts" class="btn btn-primary btn-sm">Marcar todas resueltas</button>` : ''}
          <button type="button" id="btnSendTestAlert" class="btn btn-secondary btn-sm">Probar alerta</button>
        </div>
      </div>
      <div class="alert-channel-hint">
        ${this.externalAlertChannel
          ? '✅ Canal externo activo (Telegram / Webhook configurado en .env): recibirás avisos inmediatos ante cualquier fallo.'
          : 'ℹ️ Alertas visibles en este panel. Si querés recibirlas al instante en el celular, configurá <code>ALERT_TELEGRAM_BOT_TOKEN</code> + <code>ALERT_TELEGRAM_CHAT_ID</code> o <code>ALERT_WEBHOOK_URL</code> (ej. ntfy.sh) en <code>.env</code>.'}
      </div>
      <div class="panel-items-list">${cardsHtml}</div>
    `;
  }

  _renderPhotoCurationSection() {
    const filterButtons = [
      { key: 'pending', label: `Pendientes (${this.pendingPhotosCount})` },
      { key: 'approved', label: 'Aprobadas' },
      { key: 'rejected', label: 'Descartadas' },
    ].map(f => `
      <button type="button" class="panel-filter-pill ${this.photoStatusFilter === f.key ? 'active' : ''}" data-photo-filter="${f.key}">
        ${f.label}
      </button>
    `).join('');

    const cardsHtml = this.generatedPhotos.length === 0
      ? `<div class="panel-empty">No hay fotos en esta vista (${this._escapeHtml(this.photoStatusFilter)}).</div>`
      : this.generatedPhotos.map(item => {
          const pasos = Array.isArray(item.ai_response?.pasos) ? item.ai_response.pasos : [];
          const ingredients = Array.isArray(item.ai_response?.ingredients) ? item.ai_response.ingredients : [];
          const isPending = item.review_status === 'pending';
          const statusClass = item.review_status === 'approved' ? 'active' : (item.review_status === 'rejected' ? 'paused' : 'pending');
          const statusLabel = item.review_status === 'approved'
            ? `En catálogo (${item.approved_catalog_plate_id || ''})`
            : (item.review_status === 'rejected' ? 'Descartada' : 'Pendiente');

          return `
            <article class="panel-item-card curation-card" data-log-id="${this._escapeHtml(item.id)}">
              <div class="curation-layout">
                <div class="curation-media">
                  <img src="${this._escapeHtml(item.image_url)}" alt="${this._escapeHtml(item.plate_name)}" loading="lazy" />
                  ${isPending ? `
                    <label class="curation-batch-check">
                      <input type="checkbox" class="curation-checkbox" value="${this._escapeHtml(item.id)}" />
                      <span>Seleccionar para lote</span>
                    </label>
                  ` : ''}
                </div>

                <div class="curation-details">
                  <div class="panel-item-top">
                    <div class="panel-item-identity">
                      <div class="panel-item-name">
                        <span>${this._escapeHtml(item.plate_name)}</span>
                        <span class="panel-status-pill ${statusClass}">${this._escapeHtml(statusLabel)}</span>
                        <span class="panel-status-pill synced">${item.modo === 'frio' ? 'Frío' : 'Caliente'}</span>
                      </div>
                      <div class="panel-item-email">
                        Generada por <strong>${this._escapeHtml(item.user_email)}</strong>
                        ${item.nutritionist_email ? ` · Consultorio: ${this._escapeHtml(item.nutritionist_email)}` : ''}
                      </div>
                    </div>
                  </div>

                  ${item.user_prompt ? `
                    <div class="curation-meta-block">
                      <span class="curation-meta-label">Prompt del usuario</span>
                      <p>&ldquo;${this._escapeHtml(item.user_prompt)}&rdquo;</p>
                    </div>
                  ` : ''}

                  ${ingredients.length > 0 ? `
                    <div class="curation-meta-block">
                      <span class="curation-meta-label">Ingredientes / Cuadrantes</span>
                      <p>${this._escapeHtml(ingredients.join(' · '))}</p>
                    </div>
                  ` : ''}

                  ${pasos.length > 0 ? `
                    <div class="curation-meta-block">
                      <span class="curation-meta-label">Respuesta de la IA (3 pasos)</span>
                      <ol class="curation-steps-list">
                        ${pasos.map(step => `<li>${this._escapeHtml(step)}</li>`).join('')}
                      </ol>
                    </div>
                  ` : ''}

                  ${item.image_prompt ? `
                    <details class="curation-prompt-details">
                      <summary>Ver prompt fotográfico enviado al modelo</summary>
                      <p>${this._escapeHtml(item.image_prompt)}</p>
                    </details>
                  ` : ''}

                  ${isPending ? `
                    <form class="curation-approve-form" data-form="approve-photo" data-id="${this._escapeHtml(item.id)}">
                      <label>
                        <span>Nombre para el catálogo</span>
                        <input type="text" name="nombre" value="${this._escapeHtml(item.plate_name)}" required />
                      </label>
                      <div class="curation-actions-row">
                        <button type="submit" class="btn btn-primary btn-sm">Aprobar y sumar al catálogo</button>
                        <button type="button" class="btn btn-secondary btn-sm btn-danger-outline" data-action="reject-photo" data-id="${this._escapeHtml(item.id)}">Descartar</button>
                      </div>
                    </form>
                  ` : ''}
                </div>
              </div>
            </article>
          `;
        }).join('');

    return `
      <section class="panel-card">
        <div class="curation-toolbar">
          <div class="curation-filters">${filterButtons}</div>
          <div class="curation-batch-actions">
            ${this.photoStatusFilter === 'pending' && this.generatedPhotos.length > 0 ? `
              <button type="button" id="btnApproveSelectedBatch" class="btn btn-primary btn-sm">Aprobar seleccionadas en lote</button>
            ` : ''}
            <button type="button" id="btnExportApprovedCatalog" class="btn btn-secondary btn-sm">Exportar aprobadas (JSON)</button>
          </div>
        </div>
      </section>

      <section class="panel-list-section">
        <div class="panel-items-list">${cardsHtml}</div>
      </section>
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

    // Superadmin: cambiar entre Nutricionistas y Fotos IA
    this.container.querySelectorAll('button[data-admin-subtab]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        this.adminSubTab = btn.getAttribute('data-admin-subtab') || 'nutritionists';
        await this.init(this.user);
      });
    });

    // Superadmin: filtrar estado de fotos IA
    this.container.querySelectorAll('button[data-photo-filter]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        this.photoStatusFilter = btn.getAttribute('data-photo-filter') || 'pending';
        await this.init(this.user);
      });
    });

    // Superadmin: filtrar estado de alertas
    this.container.querySelectorAll('button[data-alert-filter]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        this.alertStatusFilter = btn.getAttribute('data-alert-filter') || 'open';
        await this.init(this.user);
      });
    });

    // Superadmin: marcar alerta individual como resuelta
    this.container.querySelectorAll('button[data-action="resolve-alert"]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const id = btn.getAttribute('data-id');
        const res = await fetch(`/api/admin/alerts/${id}/resolve`, {
          method: 'POST',
          credentials: 'same-origin',
        });
        if (!res.ok) {
          showToast('No se pudo resolver la alerta', 'error');
          return;
        }
        showToast('Alerta marcada como resuelta', 'success');
        await this.init(this.user);
      });
    });

    // Superadmin: resolver todas las alertas activas
    const btnResolveAll = this.container.querySelector('#btnResolveAllAlerts');
    if (btnResolveAll) {
      btnResolveAll.addEventListener('click', async () => {
        const res = await fetch('/api/admin/alerts/resolve-all', {
          method: 'POST',
          credentials: 'same-origin',
        });
        if (!res.ok) {
          showToast('No se pudieron resolver las alertas', 'error');
          return;
        }
        showToast('Todas las alertas marcadas como resueltas', 'success');
        await this.init(this.user);
      });
    }

    // Superadmin: enviar alerta de prueba
    const btnTestAlert = this.container.querySelector('#btnSendTestAlert');
    if (btnTestAlert) {
      btnTestAlert.addEventListener('click', async () => {
        const res = await fetch('/api/admin/alerts/test', {
          method: 'POST',
          credentials: 'same-origin',
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
          showToast(data.detail || 'No se pudo enviar la alerta de prueba', 'error');
          return;
        }
        showToast(
          data.notified_externally ? 'Alerta creada y enviada al canal externo' : 'Alerta de prueba creada en el panel',
          'success'
        );
        await this.init(this.user);
      });
    }

    // Superadmin: aprobar foto individual
    this.container.querySelectorAll('form[data-form="approve-photo"]').forEach((form) => {
      form.addEventListener('submit', async (e) => {
        e.preventDefault();
        const id = form.getAttribute('data-id');
        const fd = new FormData(form);
        const nombre = String(fd.get('nombre') || '').trim();
        const res = await fetch(`/api/admin/generated-images/${id}/approve`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          credentials: 'same-origin',
          body: JSON.stringify({ nombre }),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
          showToast(data.detail || 'No se pudo aprobar la foto', 'error');
          return;
        }
        showToast(`Incorporada al catálogo como ${data.approved_catalog_plate_id}`, 'success');
        await this.init(this.user);
      });
    });

    // Superadmin: descartar foto individual
    this.container.querySelectorAll('button[data-action="reject-photo"]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const id = btn.getAttribute('data-id');
        const res = await fetch(`/api/admin/generated-images/${id}/reject`, {
          method: 'POST',
          credentials: 'same-origin',
        });
        if (!res.ok) {
          showToast('No se pudo descartar la foto', 'error');
          return;
        }
        showToast('Foto descartada', 'info');
        await this.init(this.user);
      });
    });

    // Superadmin: aprobar seleccionadas en lote
    const btnBatch = this.container.querySelector('#btnApproveSelectedBatch');
    if (btnBatch) {
      btnBatch.addEventListener('click', async () => {
        const checked = Array.from(this.container.querySelectorAll('.curation-checkbox:checked')).map(el => el.value);
        if (checked.length === 0) {
          showToast('Marcá al menos una foto para aprobar en lote', 'warning');
          return;
        }
        const res = await fetch('/api/admin/generated-images/approve-batch', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          credentials: 'same-origin',
          body: JSON.stringify({ ids: checked }),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
          showToast(data.detail || 'No se pudo aprobar el lote', 'error');
          return;
        }
        showToast(`${data.approved_count} foto(s) sumadas al catálogo`, 'success');
        await this.init(this.user);
      });
    }

    // Superadmin: exportar fotos aprobadas a JSON
    const btnExport = this.container.querySelector('#btnExportApprovedCatalog');
    if (btnExport) {
      btnExport.addEventListener('click', async () => {
        const res = await fetch('/api/admin/generated-images/export-approved', { credentials: 'same-origin' });
        if (!res.ok) {
          showToast('No se pudo exportar el catálogo aprobado', 'error');
          return;
        }
        const data = await res.json();
        const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `antirrecetario_curados_${new Date().toISOString().slice(0, 10)}.json`;
        a.click();
        URL.revokeObjectURL(url);
        showToast(`Exportados ${data.total} platos aprobados`, 'success');
      });
    }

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
