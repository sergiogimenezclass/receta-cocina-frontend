import '../helpers/setup-env.js';
import test from 'node:test';
import assert from 'node:assert';
import { AssemblerComponent } from '../../js/components/assembler.js';
import { storage } from '../../js/services/storage.js';

test('AssemblerComponent - Integración de matching con catálogo y cola de fotos', async () => {
  await storage.clearGenerationQueue();
  const assembler = new AssemblerComponent('assembler');

  // Caso 1: Coincidencia 100% con plate_cat_01 (Bife con puré y rúcula, caliente)
  assembler.selected.Proteina = ['comp_prot_3'];
  assembler.selected.Carbohidrato = ['comp_carb_3'];
  assembler.selected.Vegetal = ['comp_veg_1'];
  assembler.selected.Grasa = ['comp_fat_1'];
  assembler.plateMode = 'caliente';

  const res100 = await assembler.updateCatalogMatch();
  assert.equal(res100.matched, true);
  assert.equal(res100.score, 100);
  assert.equal(assembler.matchedPlateImage, 'img/platos/plate_cat_01.jpg');
  assert.equal(assembler.showPhotoView, true);

  // Renderizar y verificar que el HTML incluye la foto del catálogo
  await assembler.render();
  const html100 = assembler.container.innerHTML;
  assert.ok(html100.includes('src="img/platos/plate_cat_01.jpg"'));
  assert.ok(html100.includes('id="visualPlatePhotoFrame"'));
  assert.ok(html100.includes('id="modalPlateZoom"'));
  assert.ok(html100.includes('id="btnTogglePlateView"'));
  assert.ok(!html100.includes('100% coincidencia'), 'No debe mostrar porcentaje de coincidencia al usuario');

  // Caso 2: Coincidencia parcial (80% - cambia solo la grasa) NO debe usar foto del catálogo con umbral 100%
  await storage.clearGenerationQueue();
  assembler.selected.Proteina = ['comp_prot_3'];
  assembler.selected.Carbohidrato = ['comp_carb_3'];
  assembler.selected.Vegetal = ['comp_veg_1'];
  assembler.selected.Grasa = ['comp_fat_2']; // Palta en vez de Oliva -> 80%
  assembler.plateMode = 'caliente';

  const resPartial = await assembler.updateCatalogMatch();
  assert.equal(resPartial.score, 80);
  assert.equal(resPartial.matched, false);
  assert.equal(assembler.matchedPlateImage, null);

  const queue = await storage.getGenerationQueue();
  assert.equal(queue.length, 1, 'Debe haber encolado el plato que no alcanzó 100%');
  assert.equal(queue[0].status, 'pending');
});
