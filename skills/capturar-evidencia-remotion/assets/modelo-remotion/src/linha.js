// Geometria e linha do tempo da evidência. As coordenadas das capturas são 1920x1080;
// a tela da aplicação ocupa a área abaixo da faixa do topo, com a mesma proporção.
import dadosJson from './dados.json';

export const dados = dadosJson;

export const FPS = 20;
export const W = 1600;
export const H = 900;
export const FAIXA = 64;
export const S = (H - FAIXA) / 1080;
export const IMG_W = 1920 * S;
export const IMG_H = 1080 * S;
export const OX = (W - IMG_W) / 2;
export const OY = FAIXA;

export const saida = (x, y) => ({ X: OX + x * S, Y: OY + y * S });
export const caixaSaida = (b, folga = 0) => ({
  x: OX + b.x * S - folga,
  y: OY + b.y * S - folga,
  w: b.w * S + 2 * folga,
  h: b.h * S + 2 * folga,
});

const INTRO = 12; // controle visível, seta e contorno aparecem antes de o ponteiro sair
const SEGURA = 6; // ponta parada sobre o controle antes do clique
const TROCA = 3; // quadros entre o início do clique e a captura do resultado
const ENTRADA = 8; // atraso dos destaques numa cena sem clique
const ms = v => Math.round((v / 1000) * FPS);

// Ponto inicial do ponteiro (coordenadas da captura), escolhido na preparação: área vazia, longe dos destaques.
const P0 = dados.ponteiroInicial ?? { x: 960, y: 900 };

export function montarLinha() {
  let quadro = 0;
  let pos = P0;
  const cenas = dados.cenas.map((c, i) => {
    const inicio = quadro;
    if (c.alvo) {
      const a = saida(pos.x, pos.y);
      const b = saida(c.alvo.x, c.alvo.y);
      const dist = Math.hypot(b.X - a.X, b.Y - a.Y);
      const mov = Math.max(12, Math.min(24, Math.round(dist / 24)));
      const inicioMov = inicio + INTRO;
      const clique = inicioMov + mov + SEGURA;
      const troca = clique + TROCA;
      const fim = troca + ms(c.pausaMs);
      const cena = { ...c, indice: i, inicio, inicioMov, fimMov: inicioMov + mov, clique, troca, fim, de: pos, para: { x: c.alvo.x, y: c.alvo.y } };
      pos = cena.para;
      quadro = fim;
      return cena;
    }
    const fim = inicio + ENTRADA + ms(c.pausaMs);
    quadro = fim;
    return { ...c, indice: i, inicio, troca: inicio, destaques: inicio + ENTRADA, fim, de: pos, para: pos };
  });
  return { cenas, total: quadro };
}

const suave = t => t * t * (3 - 2 * t);

// Posição do ponteiro (coordenadas da captura) no quadro f: parado, ou percorrendo o trajeto da cena.
export function posicaoPonteiro(cenas, f) {
  for (const c of cenas) {
    if (f < c.inicio || f >= c.fim) continue;
    if (c.inicioMov === undefined || f < c.inicioMov) return c.de;
    if (f >= c.fimMov) return c.para;
    const t = suave((f - c.inicioMov) / (c.fimMov - c.inicioMov));
    return { x: c.de.x + (c.para.x - c.de.x) * t, y: c.de.y + (c.para.y - c.de.y) * t };
  }
  return cenas[cenas.length - 1].para;
}
