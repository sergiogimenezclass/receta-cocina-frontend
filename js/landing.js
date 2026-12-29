/**
 * LandingController:
 * - Registra el Service Worker (/sw.js) en scope '/' para habilitar beforeinstallprompt desde la landing.
 * - Al instalar desde la landing, la PWA instalada abre directamente en /app (manifest.start_url = "/app").
 * - Ofrece modal <dialog closedby="any"> con instrucciones específicas si el navegador no expone prompt nativo (ej. iOS Safari).
 * - Aplica fallback ligero con IntersectionObserver para animaciones de revelado si el navegador no soporta scroll-driven animations.
 */

let deferredPrompt = null;
let isAppInstalled = false;
let supportsDisplayTransition;

function isIosDevice() {
  if (typeof window === 'undefined') return false;
  const ua = (window.navigator.userAgent || '').toLowerCase();
  const isTouchMac = window.navigator.platform === 'MacIntel' && (window.navigator.maxTouchPoints || 0) > 1;
  return (/iphone|ipad|ipod/.test(ua) || isTouchMac) && !window.MSStream;
}

function isIosInAppOrNonSafari() {
  if (!isIosDevice()) return false;
  const ua = (window.navigator.userAgent || '').toLowerCase();
  return /crios|fxios|edgios|opios|whatsapp|fban|fbav|instagram/.test(ua);
}

function isIosStandaloneWebClip() {
  if (typeof window === 'undefined') return false;
  return window.navigator.standalone === true;
}

function canTransitionDisplay() {
  if (supportsDisplayTransition !== undefined) return supportsDisplayTransition;
  if (!window.CSS?.supports?.('transition-behavior', 'allow-discrete') || !document.body) {
    return false;
  }
  const probe = document.createElement('div');
  probe.style.cssText = 'transition: display 1s allow-discrete !important; display: block;';
  document.body.appendChild(probe);
  getComputedStyle(probe).display;
  probe.style.display = 'none';
  supportsDisplayTransition = getComputedStyle(probe).display === 'block';
  probe.remove();
  return supportsDisplayTransition;
}

function supportsTopLayerExit() {
  return Boolean(window.CSS?.supports?.('overlay', 'auto') && canTransitionDisplay());
}

async function closeTopLayer(dialog) {
  if (!dialog || !dialog.open) return;

  if (!supportsTopLayerExit()) {
    dialog.setAttribute('data-closing', '');
    const animations = typeof dialog.getAnimations === 'function'
      ? dialog.getAnimations({ subtree: true })
      : [];
    if (animations.length > 0) {
      await Promise.race([
        Promise.allSettled(animations.map((a) => a.finished)),
        new Promise((resolve) => setTimeout(resolve, 600))
      ]);
    }
    if (!dialog.hasAttribute('data-closing')) return;
    dialog.removeAttribute('data-closing');
  }

  dialog.close();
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
      btn.setAttribute('title', 'Antirrecetario ya está instalada. Ir a la app.');
    }
  });
}

function openInstallGuideModal() {
  const dialog = document.getElementById('modalInstallGuide');
  const body = document.getElementById('installGuideBody');
  const title = document.getElementById('installGuideTitle');
  if (!dialog || !body || !title) return;

  dialog.removeAttribute('data-closing');

  if (isIosDevice()) {
    title.textContent = 'Instalar Antirrecetario en iPhone / iPad';
    const openSafariHint = isIosInAppOrNonSafari()
      ? '<li>Si abriste este link desde WhatsApp u otro navegador, tocá primero el ícono de <strong>Safari</strong> para abrirlo ahí.</li>'
      : '';
    body.innerHTML = `
      <p>En iPhone podés instalar la app desde Safari (al abrir el ícono entra directo al constructor de platos):</p>
      <ol>
        ${openSafariHint}
        <li>Tocá el botón <strong>Compartir</strong> (cuadrado con flecha hacia arriba) en la barra inferior de Safari.</li>
        <li>Elegí <strong>"Agregar a pantalla de inicio"</strong> y tocá <strong>Agregar</strong>.</li>
      </ol>
    `;
  } else {
    title.textContent = 'Instalar Antirrecetario en tu dispositivo';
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
    btnClose.addEventListener('click', () => closeTopLayer(dialog));
  }

  const btnOk = document.getElementById('btnOkInstallGuide');
  if (btnOk) {
    btnOk.addEventListener('click', () => closeTopLayer(dialog));
  }

  dialog.addEventListener('cancel', (event) => {
    if (!supportsTopLayerExit()) {
      event.preventDefault();
      closeTopLayer(dialog);
    }
  });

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
        closeTopLayer(dialog);
      }
    });
  }
}

function setupScrollRevealFallback() {
  if (typeof window === 'undefined' || typeof IntersectionObserver === 'undefined') return;

  const prefersMotion = window.matchMedia?.('(prefers-reduced-motion: no-preference)').matches;
  if (!prefersMotion) return;

  const supportsScrollDriven = Boolean(
    window.CSS?.supports?.('(animation-timeline: view()) and (animation-range: entry)')
  );
  if (supportsScrollDriven) return;

  const elements = document.querySelectorAll('[data-reveal]');
  if (elements.length === 0) return;

  document.documentElement.classList.add('js-reveal-ready');

  const observer = new IntersectionObserver(
    (entries) => {
      for (const entry of entries) {
        if (entry.isIntersecting) {
          entry.target.classList.add('is-visible');
          observer.unobserve(entry.target);
        }
      }
    },
    { threshold: 0.12, rootMargin: '0px 0px -32px 0px' }
  );

  elements.forEach((el) => observer.observe(el));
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
  if (isIosStandaloneWebClip()) {
    window.location.replace('/app');
    return;
  }

  registerServiceWorkerForInstall();
  setupDialogLightDismissFallback();
  setupScrollRevealFallback();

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
