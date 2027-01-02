// ¿Se dejan probar los clics y el teclado en Power BI Desktop? Se conecta a su WebView2, dice qué hay
// en la página, la recorre con el tabulador y le hace un clic a una barra. Solo datos inventados.
// Uso: node manejar.mjs <carpeta de imágenes>
import { chromium } from 'playwright';
import { join } from 'node:path';

const carpeta = process.argv[2];
const corto = (texto, largo = 160) => (texto ?? '').replace(/\s+/g, ' ').trim().slice(0, largo);

const navegador = await chromium.connectOverCDP('http://127.0.0.1:9222', { timeout: 30000 });
const paginas = navegador.contexts().flatMap((contexto) => contexto.pages());
for (const pagina of paginas) console.log(`vista: ${corto(pagina.url(), 110)}`);
const informe = paginas.find((pagina) => pagina.url().includes('reportView'));
if (!informe) throw new Error('no aparece la vista del informe');

// Los avisos de bienvenida, por si volvieron.
for (const nombre of ['Cerrar', 'Close']) {
  const botones = informe.getByRole('button', { name: nombre, exact: true });
  for (let i = (await botones.count()) - 1; i >= 0; i--) {
    const caja = await botones.nth(i).boundingBox();
    console.log(`botón «${nombre}»: ${JSON.stringify(caja)}`);
  }
}

const mirar = () =>
  informe.evaluate(() => {
    const limpio = (t, n) => (t ?? '').replace(/\s+/g, ' ').trim().slice(0, n);
    const clases = new Map();
    for (const e of document.querySelectorAll('*'))
      for (const c of e.classList) if (/visual|canvas|display|page|explor/i.test(c)) clases.set(c, (clases.get(c) ?? 0) + 1);
    const visuales = [...document.querySelectorAll('.visualContainer, visual-container')].map((e) => {
      const r = e.getBoundingClientRect();
      return `${e.tagName.toLowerCase()} [${Math.round(r.x)},${Math.round(r.y)} ${Math.round(r.width)}×${Math.round(r.height)}] `
        + `aria «${limpio(e.getAttribute('aria-label') ?? e.querySelector('[aria-label]')?.getAttribute('aria-label'), 120)}» texto «${limpio(e.innerText, 200)}»`;
    });
    return { clases: [...clases].map(([c, n]) => `${c}×${n}`).join(' ').slice(0, 3500), visuales, ancho: innerWidth, alto: innerHeight, escala: devicePixelRatio };
  });
const antes = await mirar();
console.log(`ventana ${antes.ancho}×${antes.alto}, escala ${antes.escala}`);
console.log(`clases: ${antes.clases}`);
for (const v of antes.visuales.slice(0, 40)) console.log(`  ${v}`);

for (const selector of ['.displayArea', '.canvasFlexBox', '.visualContainerHost', '.exploreCanvas', '.pageContainer', '.canvas']) {
  const zona = informe.locator(selector).first();
  if (!(await zona.count())) continue;
  const caja = await zona.boundingBox();
  console.log(`zona ${selector}: ${JSON.stringify(caja)}`);
  if (caja && caja.width > 300 && caja.height > 200)
    await zona.screenshot({ path: join(carpeta, `zona${selector}.png`), timeout: 15000 }).catch((e) => console.log(`  sin imagen: ${corto(e.message)}`));
}

// El teclado: por dónde pasa el foco.
const foco = () =>
  informe.evaluate(() => {
    const e = document.activeElement;
    return `${e?.tagName.toLowerCase()} «${(e?.getAttribute('aria-label') ?? e?.innerText ?? '').replace(/\s+/g, ' ').slice(0, 90)}»`;
  });
await informe.bringToFront().catch(() => {});
for (const tecla of ['Control+F6', 'Control+F6', 'Tab', 'Tab', 'Tab', 'Tab', 'Tab', 'Tab', 'Tab', 'Tab', 'Enter', 'Tab', 'Tab', 'Tab', 'Escape']) {
  await informe.keyboard.press(tecla);
  await informe.waitForTimeout(250);
  console.log(`${tecla}: ${await foco()}`);
}

// El clic: una barra filtra las tarjetas y la tabla.
const barras = informe.locator('svg rect.column, svg .column, svg path.column, [role=option] rect, rect[role=option]');
console.log(`barras: ${await barras.count()}`);
if (await barras.count()) {
  await barras.first().click({ force: true, timeout: 10000 }).catch((e) => console.log(`clic: ${corto(e.message)}`));
  await informe.waitForTimeout(3000);
  const despues = await mirar();
  for (const v of despues.visuales.slice(0, 40)) console.log(`  después del clic: ${v}`);
}
await informe.screenshot({ path: join(carpeta, 'vista.png'), timeout: 20000 }).catch((e) => console.log(`vista: ${corto(e.message)}`));
process.exit(0);
