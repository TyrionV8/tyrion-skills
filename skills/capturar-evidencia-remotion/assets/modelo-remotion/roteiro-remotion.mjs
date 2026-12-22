#!/usr/bin/env node
// Executa um roteiro de evidência num Chrome aberto com depuração remota (CDP) e grava capturas 1920x1080.
// Para cada passo registra o ponto clicado, a caixa do controle e as caixas a destacar no resultado,
// que a composição do Remotion usa para setas, contornos e lupas.
// Uso: CDP_PORTA=9333 node roteiro-remotion.mjs <roteiro.json> <pasta-saida>
// O roteiro escolhe a aba pela propriedade "aba" (trecho da URL; padrão "localhost").
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

const [arquivo, saida] = process.argv.slice(2);
const roteiro = JSON.parse(readFileSync(arquivo, 'utf8'));
mkdirSync(saida, { recursive: true });
const BASE = `http://127.0.0.1:${process.env.CDP_PORTA || '9333'}`;
const trechoAba = roteiro.aba || 'localhost';
const aba = (await (await fetch(`${BASE}/json`)).json()).find(t => t.type === 'page' && t.url.includes(trechoAba));
if (!aba) throw new Error(`Nenhuma aba com "${trechoAba}" na URL no Chrome de testes.`);

function conectar(url) {
  const ws = new WebSocket(url);
  let seq = 0;
  const pendentes = new Map();
  ws.addEventListener('message', m => {
    const d = JSON.parse(m.data);
    if (d.id && pendentes.has(d.id)) {
      const { ok, erro } = pendentes.get(d.id);
      pendentes.delete(d.id);
      d.error ? erro(new Error(JSON.stringify(d.error))) : ok(d.result);
    }
  });
  const pronto = new Promise(r => ws.addEventListener('open', r, { once: true }));
  const chamar = (method, params = {}) =>
    new Promise((ok, erro) => {
      const id = ++seq;
      pendentes.set(id, { ok, erro });
      ws.send(JSON.stringify({ id, method, params }));
    });
  return { ws, pronto, chamar };
}

const pagina = conectar(aba.webSocketDebuggerUrl);
const navegador = conectar((await (await fetch(`${BASE}/json/version`)).json()).webSocketDebuggerUrl);
await Promise.all([pagina.pronto, navegador.pronto]);
const cdp = pagina.chamar;
const dormir = ms => new Promise(r => setTimeout(r, ms));
const avaliar = async expr => (await cdp('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true })).result.value;

await cdp('Emulation.setDeviceMetricsOverride', { width: 1920, height: 1080, deviceScaleFactor: 1, mobile: false });
await cdp('Page.bringToFront');
const aplicarTema = () => roteiro.tema && avaliar(`document.documentElement.classList.toggle('dark', ${roteiro.tema === 'escuro'})`);
await aplicarTema();

let n = 0;
const foto = async () => {
  const caminho = join(saida, `${String(++n).padStart(3, '0')}.png`);
  const { data } = await cdp('Page.captureScreenshot', { format: 'png' });
  writeFileSync(caminho, Buffer.from(data, 'base64'));
  return caminho;
};

// Caixa de um elemento visível ({sel, texto?, indice?}) ou de um trecho de texto da página ({textoNo}).
// {unir: [...]} devolve a menor caixa que contém todas as partes.
const CAIXAS = `
  const visivel = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const caixa = r => ({ x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) });
  function medir(d) {
    if (d.unir) {
      const partes = d.unir.map(medir);
      if (partes.some(p => !p)) return null;
      const x = Math.min(...partes.map(p => p.x)), y = Math.min(...partes.map(p => p.y));
      return { x, y, w: Math.max(...partes.map(p => p.x + p.w)) - x, h: Math.max(...partes.map(p => p.y + p.h)) - y };
    }
    if (d.textoNo) {
      const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      let no;
      while ((no = w.nextNode())) {
        const i = no.data.indexOf(d.textoNo);
        if (i < 0) continue;
        const r = document.createRange();
        r.setStart(no, i);
        r.setEnd(no, i + d.textoNo.length);
        const b = r.getBoundingClientRect();
        if (b.width > 0) return caixa(b);
      }
      return null;
    }
    let els = [...document.querySelectorAll(d.sel)].filter(visivel);
    if (d.texto) els = els.filter(e => [e.innerText, e.value, e.getAttribute('aria-label'), e.title].join(' ').includes(d.texto));
    const e = els[d.indice ?? 0];
    return e ? caixa(e.getBoundingClientRect()) : null;
  }`;

async function medirRealces(lista = []) {
  const caixas = [];
  for (const r of lista) {
    const c = await avaliar(`(() => { ${CAIXAS}; return medir(${JSON.stringify(r)}); })()`);
    if (!c) throw new Error(`Realce não encontrado: ${JSON.stringify(r)}`);
    caixas.push({ ...c, rotulo: r.rotulo ?? null, lado: r.lado ?? null, lupa: r.lupa ?? false });
  }
  return caixas;
}

async function localizar({ sel, texto, indice = 0, rolar = true }) {
  const expr = `(() => { ${CAIXAS};
    const visivel2 = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
    let els = [...document.querySelectorAll(${JSON.stringify(sel)})].filter(visivel2);
    const t = ${JSON.stringify(texto ?? null)};
    if (t) els = els.filter(e => [e.innerText, e.value, e.getAttribute('aria-label'), e.title].join(' ').includes(t));
    const e = els[${indice}];
    if (!e) return null;
    ${rolar ? "e.scrollIntoView({ block: 'nearest', inline: 'nearest' });" : ''}
    const r = e.getBoundingClientRect();
    return { x: Math.round(r.left + r.width / 2), y: Math.round(r.top + r.height / 2), caixa: caixa(r) };
  })()`;
  for (let i = 0; i < 40; i++) {
    const p = await avaliar(expr);
    if (p) return p;
    await dormir(500);
  }
  throw new Error(`Alvo não encontrado: ${JSON.stringify({ sel, texto, indice })}`);
}

const registros = [];
for (const passo of roteiro.passos) {
  if (passo.downloads) {
    await navegador.chamar('Browser.setDownloadBehavior', { behavior: 'allow', downloadPath: passo.downloads });
    continue;
  }
  if (passo.nav) {
    await cdp('Page.navigate', { url: passo.nav });
    await dormir(passo.espera ?? 8000);
    await aplicarTema();
  } else if (passo.js) {
    await avaliar(passo.js);
    await dormir(passo.espera ?? 400);
  } else if (passo.foto) {
    await dormir(passo.espera ?? 0);
    const depois = await foto();
    registros.push({
      etapa: passo.etapa, legenda: passo.legenda, pausa: passo.pausa ?? 2500, depois, realces: await medirRealces(passo.realces),
      semPonteiro: passo.semPonteiro ?? false, arquivo: passo.arquivo ?? null,
    });
  } else if (passo.alvo) {
    const p = await localizar(passo.alvo);
    await dormir(400);
    const antes = await foto();
    await cdp('Input.dispatchMouseEvent', { type: 'mouseMoved', x: p.x, y: p.y });
    await dormir(150);
    await cdp('Input.dispatchMouseEvent', { type: 'mousePressed', x: p.x, y: p.y, button: 'left', clickCount: 1 });
    await cdp('Input.dispatchMouseEvent', { type: 'mouseReleased', x: p.x, y: p.y, button: 'left', clickCount: 1 });
    await dormir(passo.espera ?? 1500);
    // Afasta o ponteiro real do controle antes da captura, para o estado de foco/hover não esconder o resultado.
    await cdp('Input.dispatchMouseEvent', { type: 'mouseMoved', x: 1910, y: 1070 });
    await dormir(250);
    const depois = await foto();
    registros.push({
      etapa: passo.etapa, legenda: passo.legenda, pausa: passo.pausa ?? 2500, antes, depois,
      alvo: { x: p.x, y: p.y, caixa: p.caixa, rotulo: passo.alvo.rotulo ?? null, lado: passo.alvo.lado ?? null },
      realces: await medirRealces(passo.realces),
    });
  }
  process.stdout.write(`passo: ${passo.legenda ?? Object.keys(passo)[0]}\n`);
}
writeFileSync(join(saida, 'registros.json'), JSON.stringify(registros, null, 2));
pagina.ws.close();
navegador.ws.close();
