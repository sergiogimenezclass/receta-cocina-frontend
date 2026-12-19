import '../helpers/setup-env.js';
import test from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { AssemblerComponent } from '../../js/components/assembler.js';

test('Contrato DOM Assembler - Renderizado de elementos obligatorios para eventos JS', async () => {
  const assembler = new AssemblerComponent('assembler');
  await assembler.render();
  const html = assembler.container.innerHTML;

  // 1. Selector de modo caliente / frío
  assert.ok(html.includes('data-mode="caliente"'), 'Falta botón con data-mode="caliente"');
  assert.ok(html.includes('data-mode="frio"'), 'Falta botón con data-mode="frio"');

  // 2. Título del plato
  assert.ok(html.includes('id="plateTitleDisplay"'), 'Falta elemento con id="plateTitleDisplay"');

  // 3. Cuadrantes táctiles del plato circular (para abrir selector modal)
  assert.ok(html.includes('class="visual-plate-circle"'), 'Falta contenedor .visual-plate-circle');
  assert.ok(html.includes('data-category="Proteina"'), 'Falta cuadrante táctil para Proteina');
  assert.ok(html.includes('data-category="Vegetal"'), 'Falta cuadrante táctil para Vegetal');
  assert.ok(html.includes('data-category="Carbohidrato"'), 'Falta cuadrante táctil para Carbohidrato');
  assert.ok(html.includes('data-category="Grasa"'), 'Falta cuadrante táctil para Grasa');

  // 4. Contenedores de contenido de cuadrantes (para actualización reactiva de texto)
  assert.ok(html.includes('id="quadContentProtein"'), 'Falta id="quadContentProtein"');
  assert.ok(html.includes('id="quadContentVeg"'), 'Falta id="quadContentVeg"');
  assert.ok(html.includes('id="quadContentCarb"'), 'Falta id="quadContentCarb"');
  assert.ok(html.includes('id="quadContentFat"'), 'Falta id="quadContentFat"');

  // 5. Botón y Modal de Modo Cocina (3 pasos desplegables)
  assert.ok(html.includes('id="btnOpenCookingMode"'), 'Falta botón id="btnOpenCookingMode"');
  assert.ok(html.includes('id="modalCookingMode"'), 'Falta diálogo nativo id="modalCookingMode"');
  assert.ok(html.includes('id="btnCloseCookingMode"'), 'Falta botón de cierre id="btnCloseCookingMode"');
  assert.ok(html.includes('id="cookingModalTitle"'), 'Falta título en modal id="cookingModalTitle"');
  assert.ok(html.includes('id="cookingStep0"'), 'Falta paso 1 id="cookingStep0"');
  assert.ok(html.includes('id="cookingStep1"'), 'Falta paso 2 id="cookingStep1"');
  assert.ok(html.includes('id="cookingStep2"'), 'Falta paso 3 id="cookingStep2"');
  assert.ok(html.includes('id="btnSavePlateInModal"'), 'Falta botón guardar en modal id="btnSavePlateInModal"');

  // 6. Modal selector táctil de alimentos
  assert.ok(html.includes('id="modalCategoryPicker"'), 'Falta modal id="modalCategoryPicker"');
  assert.ok(html.includes('id="categoryPickerTitle"'), 'Falta id="categoryPickerTitle"');
  assert.ok(html.includes('id="categoryPickerGrid"'), 'Falta id="categoryPickerGrid"');

  // 7. Barra de Chat (IA / DeepSeek / Gemini)
  assert.ok(html.includes('id="formAutoSelectIngredients"'), 'Falta formulario id="formAutoSelectIngredients"');
  assert.ok(html.includes('id="autoIngredientsInput"'), 'Falta input de chat id="autoIngredientsInput"');

  // 8. Colapso reactivo de plato
  assert.ok(html.includes('id="plateCompactBar"'), 'Falta contenedor de chips compactos id="plateCompactBar"');
  assert.ok(html.includes('id="visualPlateWrapper"'), 'Falta contenedor id="visualPlateWrapper"');

  // 9. Panel en vivo de Desktop
  assert.ok(html.includes('id="livePlateNameInput"'), 'Falta input de nombre en desktop id="livePlateNameInput"');
  assert.ok(html.includes('data-step="0"'), 'Falta input data-step="0"');
  assert.ok(html.includes('data-step="1"'), 'Falta input data-step="1"');
  assert.ok(html.includes('data-step="2"'), 'Falta input data-step="2"');
  assert.ok(html.includes('id="btnSavePlateLive"'), 'Falta botón guardar id="btnSavePlateLive"');
});

test('Contrato DOM app.html - Estructura base requerida por app.js', () => {
  const appHtml = fs.readFileSync(path.resolve('app.html'), 'utf-8');

  // 0. Base href para resolver assets desde /app y /app/
  assert.ok(appHtml.includes('<base href="/">'), 'app.html debe definir <base href="/">');

  // 1. Secciones de pestañas SPA que App.init() inicializa
  assert.ok(appHtml.includes('id="assembler"'), 'app.html debe tener section#assembler');
  assert.ok(appHtml.includes('id="planner"'), 'app.html debe tener section#planner');
  assert.ok(appHtml.includes('id="library"'), 'app.html debe tener section#library');
  assert.ok(appHtml.includes('id="settings"'), 'app.html debe tener section#settings');

  // 2. Botones de navegación SPA y contenedores de header
  assert.ok(appHtml.includes('data-tab="assembler"'), 'Falta botón nav data-tab="assembler"');
  assert.ok(appHtml.includes('data-tab="library"'), 'Falta botón nav data-tab="library"');
  assert.ok(appHtml.includes('id="pwa-install-container"'), 'Falta id="pwa-install-container"');
  assert.ok(appHtml.includes('id="auth-container"'), 'Falta id="auth-container"');

  // 3. Botones globales de exportación y reseteo
  assert.ok(appHtml.includes('id="btnExportJSON"'), 'Falta botón id="btnExportJSON"');
  assert.ok(appHtml.includes('id="btnResetSeed"'), 'Falta botón id="btnResetSeed"');
});

test('Contrato DOM index.html - Landing Page con instalador PWA y redirección standalone', () => {
  const landingHtml = fs.readFileSync(path.resolve('index.html'), 'utf-8');

  assert.ok(landingHtml.includes('rel="manifest" href="/manifest.webmanifest"'), 'La landing debe enlazar /manifest.webmanifest para permitir instalación directa');
  assert.ok(landingHtml.includes("window.location.replace('/app')"), 'La landing debe redirigir a /app si se abre en modo standalone');
  assert.ok(landingHtml.includes('data-install-pwa'), 'La landing debe tener botón de instalación PWA');
  assert.ok(landingHtml.includes('href="/app"'), 'La landing debe enlazar hacia /app');
  assert.ok(landingHtml.includes('href="/privacidad"'), 'La landing debe enlazar hacia /privacidad');
  assert.ok(landingHtml.includes('id="modalInstallGuide"') && landingHtml.includes('closedby="any"'), 'Debe incluir diálogo nativo con closedby="any"');
});

test('Contrato DOM LibraryComponent - Barra de filtros por macronutrientes responsive', async () => {
  const { LibraryComponent } = await import('../../js/components/library.js');
  const library = new LibraryComponent('library');
  await library.render();
  const html = library.container.innerHTML;

  assert.ok(html.includes('class="library-filter-bar"'), 'Debe incluir contenedor .library-filter-bar');
  assert.ok(html.includes('data-cat="ALL"'), 'Debe incluir filtro ALL');
  assert.ok(html.includes('data-cat="Proteina"'), 'Debe incluir filtro Proteina');
  assert.ok(html.includes('data-cat="Vegetal"'), 'Debe incluir filtro Vegetal');
  assert.ok(html.includes('data-cat="Carbohidrato"'), 'Debe incluir filtro Carbohidrato');
  assert.ok(html.includes('data-cat="Grasa"'), 'Debe incluir filtro Grasa');
  assert.ok(html.includes('filter-cat-btn active'), 'El botón inicial debe tener clase active');
});

test('Contrato DOM PlannerComponent - Diseño limpio y sin selector de actividad', async () => {
  const { PlannerComponent } = await import('../../js/components/planner.js');
  const planner = new PlannerComponent('planner');
  await planner.render();
  const html = planner.container.innerHTML;

  assert.ok(html.includes('class="planner-title"'), 'Debe incluir .planner-title');
  assert.ok(!html.includes('select-day-activity'), 'NO debe contener selector de actividad');
  assert.ok(!html.includes('🔴'), 'NO debe contener emojis de semáforo');
  assert.ok(!html.includes('🌅'), 'NO debe contener emojis de amanecer');
  assert.ok(!html.includes('🌙'), 'NO debe contener emojis de luna');
  assert.ok(html.includes('class="weekly-grid"'), 'Debe incluir contenedor .weekly-grid');
  assert.ok(html.includes('class="day-card'), 'Debe incluir tarjetas .day-card');
  assert.ok(html.includes('class="planner-day-pill'), 'Debe incluir selector móvil de días');
});

test('Integridad CSS - Todas las hojas de estilo tienen llaves balanceadas', () => {
  const cssFiles = ['css/main.css', 'css/components.css', 'css/glassmorphism.css', 'css/landing.css'];
  for (const file of cssFiles) {
    const fullPath = path.resolve(process.cwd(), file);
    if (!fs.existsSync(fullPath)) continue;
    const content = fs.readFileSync(fullPath, 'utf8');
    let balance = 0;
    for (let i = 0; i < content.length; i++) {
      if (content[i] === '{') balance++;
      if (content[i] === '}') balance--;
      assert.ok(balance >= 0, `Llave de cierre '}' sin apertura previa en ${file}`);
    }
    assert.strictEqual(balance, 0, `Llaves desbalanceadas en ${file} (sobran ${balance} llaves abiertas '{')`);
  }
});
