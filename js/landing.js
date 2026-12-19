/**
 * LandingController:
 * - Registra el Service Worker (/sw.js) en scope '/' para habilitar beforeinstallprompt desde la landing.
 * - Al instalar desde la landing, la PWA instalada abre directamente en /app (manifest.start_url = "/app").
 * - Ofrece modal <dialog closedby="any"> con instrucciones específicas si el navegador no expone prompt nativo (ej. iOS Safari).
 */

let deferredPrompt = null;
let isAppInstalled = false;

function isIosDevice() {
  if (typeof window === 'undefined') return false;
  const ua = window.navigator.userAgent.toLowerCase();
  return /iphone|ipad|ipod/.test(ua) && !window.MSStream;
}

function isStandaloneMode() {
  if (typeof window === 'undefined') return false;
  return (
    window.matchMedia('(display-mode: standalone)').matches ||
    window.navigator.standalone === true
  );
}

function updateInstallButtonsState() {
  const buttons = document.querySelectorAll('[data-install-pwa]');
  buttons.forEach((btn) => {
    if (isAppInstalled) {
      btn.setAttribute('data-installed', 'true');
      const label = btn.querySelector('[data-install-label]');
      if (label) {
        label.textContent = 'App instalada · Abrir';
      }
      btn.setAttribute('title', 'Antirecetario ya está instalada. Ir a la app.');
    }
  });
}

function openInstallGuideModal() {
  const dialog = document.getElementById('modalInstallGuide');
  const body = document.getElementById('installGuideBody');
  const title = document.getElementById('installGuideTitle');
  if (!dialog || !body || !title) return;

  if (isIosDevice()) {
    title.textContent = 'Instalar Antirecetario en iPhone / iPad';
    body.innerHTML = `
      <p>En Safari podés instalar la app en 2 pasos (al abrir el ícono entra directo al constructor de platos):</p>
      <ol>
        <li>Tocá el botón <strong>Compartir</strong> (cuadrado con flecha hacia arriba) en la barra inferior de Safari.</li>
        <li>Elegí <strong>"Agregar a pantalla de inicio"</strong> y tocá <strong>Agregar</strong>.</li>
      </ol>
    `;
  } else {
    title.textContent = 'Instalar Antirecetario en tu dispositivo';
    body.innerHTML = `
      <p>Si tu navegador no mostró el cuadro de instalación automático, podés instalarla desde el menú:</p>
      <ol>
        <li>Abrí el menú del navegador (los <strong>3 puntos ⋮</strong> arriba a la derecha en Chrome/Edge).</li>
        <li>Tocá <strong>"Instalar aplicación"</strong> o <strong>"Agregar a la pantalla principal"</strong>.</li>
      </ol>
      <p>Una vez instalada, se abre directo en el constructor de platos sin volver a pasar por esta página.</p>
    `;
  }

  if (typeof dialog.showModal === 'function' && !dialog.open) {
    dialog.showModal();
  }
}

function setupDialogLightDismissFallback() {
  const dialog = document.getElementById('modalInstallGuide');
  if (!dialog) return;

  const btnClose = document.getElementById('btnCloseInstallGuide');
  if (btnClose) {
    btnClose.addEventListener('click', () => dialog.close());
  }

  const btnOk = document.getElementById('btnOkInstallGuide');
  if (btnOk) {
    btnOk.addEventListener('click', () => dialog.close());
  }

  // Fallback obligatorio para navegadores sin soporte nativo de closedby (Safari)
  if (typeof HTMLDialogElement !== 'undefined' && !('closedBy' in HTMLDialogElement.prototype)) {
    dialog.addEventListener('click', (event) => {
      if (event.target !== dialog) return;
      const rect = dialog.getBoundingClientRect();
      const isDialogContent = (
        rect.top <= event.clientY &&
        event.clientY <= rect.top + rect.height &&
        rect.left <= event.clientX &&
        event.clientX <= rect.left + rect.width
      );
      if (!isDialogContent) {
        dialog.close();
      }
    });
  }
}

async function handleInstallClick(event) {
  event.preventDefault();

  if (isAppInstalled) {
    window.location.href = '/app';
    return;
  }

  if (deferredPrompt) {
    deferredPrompt.prompt();
    try {
      const { outcome } = await deferredPrompt.userChoice;
      if (outcome === 'accepted') {
        deferredPrompt = null;
        isAppInstalled = true;
        updateInstallButtonsState();
      }
    } catch (_) {}
    return;
  }

  openInstallGuideModal();
}

function registerServiceWorkerForInstall() {
  if (typeof window === 'undefined' || !('serviceWorker' in navigator)) return;
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js', { scope: '/' })
      .then((reg) => reg.update().catch(() => {}))
      .catch((err) => {
        console.warn('⚠️ [Landing PWA]: No se pudo registrar el Service Worker:', err);
      });
  });
}

function initLanding() {
  if (isStandaloneMode()) {
    window.location.replace('/app');
    return;
  }

  registerServiceWorkerForInstall();
  setupDialogLightDismissFallback();

  window.addEventListener('beforeinstallprompt', (e) => {
    e.preventDefault();
    deferredPrompt = e;
  });

  window.addEventListener('appinstalled', () => {
    deferredPrompt = null;
    isAppInstalled = true;
    updateInstallButtonsState();
  });

  document.querySelectorAll('[data-install-pwa]').forEach((btn) => {
    btn.addEventListener('click', handleInstallClick);
  });
}

if (typeof document !== 'undefined') {
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initLanding);
  } else {
    initLanding();
  }
}
