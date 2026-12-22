import React from 'react';
import { AbsoluteFill, Img, interpolate, staticFile, useCurrentFrame } from 'remotion';
import { FAIXA, H, IMG_H, IMG_W, OX, OY, S, W, caixaSaida, dados, montarLinha, posicaoPonteiro, saida } from './linha.js';

const AMARELO = '#facc15';
const FONTE = "'Noto Sans', 'DejaVu Sans', sans-serif";
// Cursor do tema do sistema exportado na preparação (48 px), desenhado com 40 px numa saída de 1600x900.
const CURSOR = { largura: 40, ...dados.cursor };
const { cenas, total } = montarLinha();
export const DURACAO = total;

const aparecer = (f, inicio, duracao = 8) =>
  interpolate(f, [inicio, inicio + duracao], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });

function Captura({ src }) {
  return <Img src={staticFile(src)} style={{ position: 'absolute', left: OX, top: OY, width: IMG_W, height: IMG_H }} />;
}

// Escurece o entorno e deixa as regiões destacadas com a luminosidade original.
function Escurecer({ caixas, opacidade }) {
  return (
    <svg width={W} height={H} style={{ position: 'absolute', inset: 0, opacity: opacidade }}>
      <defs>
        <mask id="furos">
          <rect x={OX} y={OY} width={IMG_W} height={IMG_H} fill="white" />
          {caixas.map((b, i) => (
            <rect key={i} x={b.x} y={b.y} width={b.w} height={b.h} rx={6} fill="black" />
          ))}
        </mask>
      </defs>
      <rect x={OX} y={OY} width={IMG_W} height={IMG_H} fill="rgba(2, 6, 23, 0.55)" mask="url(#furos)" />
    </svg>
  );
}

function Contorno({ b, opacidade }) {
  return (
    <div
      style={{
        position: 'absolute', left: b.x, top: b.y, width: b.w, height: b.h, opacity: opacidade,
        border: `3px solid ${AMARELO}`, borderRadius: 7, boxSizing: 'border-box',
        boxShadow: '0 0 0 2px rgba(0,0,0,0.45), 0 0 14px rgba(250,204,21,0.35)',
      }}
    />
  );
}

function Rotulo({ texto, x, y, opacidade, alinhar = 'esquerda' }) {
  return (
    <div
      style={{
        position: 'absolute', left: x, top: y, opacity: opacidade, transform: alinhar === 'centro' ? 'translateX(-50%)' : undefined,
        background: AMARELO, color: '#111827', fontFamily: FONTE, fontWeight: 700, fontSize: 17, lineHeight: '22px',
        padding: '3px 10px', borderRadius: 6, whiteSpace: 'nowrap', boxShadow: '0 2px 8px rgba(0,0,0,0.5)',
      }}
    >
      {texto}
    </div>
  );
}

// Rótulo ao lado da caixa, conforme o lado escolhido na preparação.
function RotuloDaCaixa({ b, texto, lado, opacidade }) {
  const ALT = 28;
  if (lado === 'direita') return <Rotulo texto={texto} x={b.x + b.w + 10} y={b.y + b.h / 2 - ALT / 2} opacidade={opacidade} />;
  if (lado === 'abaixo') return <Rotulo texto={texto} x={Math.max(OX + 6, b.x)} y={b.y + b.h + 8} opacidade={opacidade} />;
  return <Rotulo texto={texto} x={Math.max(OX + 6, b.x)} y={b.y - ALT - 8} opacidade={opacidade} />;
}

// Ampliação de um texto pequeno da captura, ligada à região original por uma linha.
function Lupa({ src, r, texto, opacidade }) {
  const folga = 10;
  const corte = { x: r.x - folga, y: r.y - folga, w: r.w + 2 * folga, h: r.h + 2 * folga };
  const z = Math.min(1.7, 900 / (corte.w * S));
  const lw = corte.w * S * z;
  const lh = corte.h * S * z;
  const b = caixaSaida(r, 5);
  const cx = b.x + b.w / 2;
  const abaixo = r.y + r.h / 2 < 540;
  const left = Math.min(Math.max(cx - lw / 2, OX + 8), OX + IMG_W - 8 - lw);
  const top = abaixo ? b.y + b.h + 56 : b.y - 56 - lh;
  const lx = Math.min(Math.max(cx, left + 24), left + lw - 24);
  return (
    <div style={{ position: 'absolute', inset: 0, opacity: opacidade }}>
      <svg width={W} height={H} style={{ position: 'absolute', inset: 0 }}>
        <line x1={lx} y1={abaixo ? b.y + b.h : b.y} x2={lx} y2={abaixo ? top : top + lh} stroke="rgba(0,0,0,0.6)" strokeWidth={6} />
        <line x1={lx} y1={abaixo ? b.y + b.h : b.y} x2={lx} y2={abaixo ? top : top + lh} stroke={AMARELO} strokeWidth={3} />
      </svg>
      <div
        style={{
          position: 'absolute', left, top, width: lw, height: lh, overflow: 'hidden', borderRadius: 8,
          border: `3px solid ${AMARELO}`, boxShadow: '0 6px 24px rgba(0,0,0,0.65)', boxSizing: 'content-box',
        }}
      >
        <Img src={staticFile(src)} style={{ position: 'absolute', width: 1920 * S * z, height: 1080 * S * z, left: -corte.x * S * z, top: -corte.y * S * z, maxWidth: 'none' }} />
      </div>
      <Rotulo texto={`${texto} (ampliado)`} x={left} y={top - 34} opacidade={1} />
    </div>
  );
}

function Seta({ alvo, progresso, opacidade }) {
  const b = caixaSaida(alvo.caixa, 6);
  const c = { x: b.x + b.w / 2, y: b.y + b.h / 2 };
  let dx = -170, dy = 120;
  if (c.x + dx < OX + 40) dx = 170;
  if (c.y + dy > H - 30) dy = -120;
  const inicio = { x: c.x + dx, y: c.y + dy };
  const dir = { x: c.x - inicio.x, y: c.y - inicio.y };
  const tx = dir.x > 0 ? (b.x - inicio.x) / dir.x : (b.x + b.w - inicio.x) / dir.x;
  const ty = dir.y > 0 ? (b.y - inicio.y) / dir.y : (b.y + b.h - inicio.y) / dir.y;
  const t = Math.max(tx, ty);
  const n = Math.hypot(dir.x, dir.y);
  const fim = { x: inicio.x + dir.x * t - (dir.x / n) * 6, y: inicio.y + dir.y * t - (dir.y / n) * 6 };
  const ponta = { x: inicio.x + (fim.x - inicio.x) * progresso, y: inicio.y + (fim.y - inicio.y) * progresso };
  const ang = Math.atan2(fim.y - inicio.y, fim.x - inicio.x);
  const cabeca = (k, cor, w) => {
    const p1 = { x: ponta.x - k * Math.cos(ang - 0.45), y: ponta.y - k * Math.sin(ang - 0.45) };
    const p2 = { x: ponta.x - k * Math.cos(ang + 0.45), y: ponta.y - k * Math.sin(ang + 0.45) };
    return <polyline points={`${p1.x},${p1.y} ${ponta.x},${ponta.y} ${p2.x},${p2.y}`} fill="none" stroke={cor} strokeWidth={w} strokeLinecap="round" strokeLinejoin="round" />;
  };
  const rotuloX = inicio.x + (dx < 0 ? -10 : 10);
  return (
    <div style={{ position: 'absolute', inset: 0, opacity: opacidade }}>
      <svg width={W} height={H} style={{ position: 'absolute', inset: 0 }}>
        <line x1={inicio.x} y1={inicio.y} x2={ponta.x} y2={ponta.y} stroke="rgba(0,0,0,0.6)" strokeWidth={9} strokeLinecap="round" />
        {cabeca(20, 'rgba(0,0,0,0.6)', 9)}
        <line x1={inicio.x} y1={inicio.y} x2={ponta.x} y2={ponta.y} stroke={AMARELO} strokeWidth={5} strokeLinecap="round" />
        {cabeca(20, AMARELO, 5)}
      </svg>
      <div style={{ position: 'absolute', left: rotuloX, top: inicio.y + (dy > 0 ? 6 : -40), transform: dx < 0 ? 'translateX(-100%)' : undefined }}>
        <Rotulo texto={alvo.rotulo} x={0} y={0} opacidade={1} />
      </div>
    </div>
  );
}

function Ponteiro({ pos, clique }) {
  const p = saida(pos.x, pos.y);
  const k = CURSOR.largura / CURSOR.natural;
  return (
    <>
      {clique > 0 && clique < 1 && (
        <div
          style={{
            position: 'absolute', left: p.X, top: p.Y, width: 2 * (10 + 22 * clique), height: 2 * (10 + 22 * clique),
            transform: 'translate(-50%, -50%)', borderRadius: '50%', border: `4px solid ${AMARELO}`, opacity: 1 - clique * 0.7,
          }}
        />
      )}
      <Img src={staticFile('cursor.png')} style={{ position: 'absolute', left: p.X - CURSOR.xhot * k, top: p.Y - CURSOR.yhot * k, width: CURSOR.largura, height: CURSOR.largura }} />
    </>
  );
}

// Identifica a captura do arquivo baixado, aberto numa aba do navegador de testes.
function NomeDoArquivo({ nome }) {
  return (
    <div
      style={{
        position: 'absolute', left: OX + 16, top: H - 52, padding: '6px 12px', borderRadius: 6,
        background: '#111827', border: '1px solid #475569', color: '#e2e8f0', fontFamily: FONTE, fontSize: 16,
      }}
    >
      Arquivo baixado, aberto no navegador: <span style={{ fontFamily: "'DejaVu Sans Mono', monospace", color: '#93c5fd' }}>{nome}</span>
    </div>
  );
}

function Faixa({ atual, legenda }) {
  return (
    <div style={{ position: 'absolute', left: 0, top: 0, width: W, height: FAIXA, background: '#0b1220', borderBottom: '1px solid #1e293b', fontFamily: FONTE }}>
      <div style={{ position: 'absolute', left: OX, top: 7, fontSize: 15, fontWeight: 700, color: '#93c5fd' }}>{dados.titulo}</div>
      <div style={{ position: 'absolute', right: OX, top: 6, display: 'flex', gap: 6 }}>
        {cenas.map((c, i) => {
          const estado = i < atual ? 'feita' : i === atual ? 'atual' : 'proxima';
          return (
            <div
              key={i}
              style={{
                fontSize: 13, fontWeight: 700, lineHeight: '18px', padding: '1px 8px', borderRadius: 999,
                background: estado === 'atual' ? AMARELO : estado === 'feita' ? '#1e3a5f' : 'transparent',
                color: estado === 'atual' ? '#111827' : estado === 'feita' ? '#cbd5e1' : '#64748b',
                border: estado === 'proxima' ? '1px solid #334155' : '1px solid transparent',
              }}
            >
              {i + 1} {c.etapa}
            </div>
          );
        })}
      </div>
      <div style={{ position: 'absolute', left: OX, top: 32, fontSize: 21, fontWeight: 700, color: '#f1f5f9' }}>
        <span style={{ color: AMARELO }}>{atual + 1}/{cenas.length}</span>&nbsp;&nbsp;{legenda}
      </div>
    </div>
  );
}

export function Evidencia() {
  const f = useCurrentFrame();
  const c = cenas.find(x => f >= x.inicio && f < x.fim) ?? cenas[cenas.length - 1];
  const antesDaTroca = c.alvo && f < c.troca;
  const imagem = antesDaTroca ? c.antes : c.depois;
  const inicioDestaques = c.alvo ? c.troca + 6 : c.destaques;
  // Entrada curta (3 quadros): cada quadro do escurecimento altera a tela inteira e pesa no GIF.
  const opDestaques = antesDaTroca ? 0 : aparecer(f, inicioDestaques, 3);
  const caixas = c.realces.map(r => caixaSaida(r, 5));
  const clique = c.alvo ? interpolate(f, [c.clique, c.clique + 6], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }) : 0;
  const opAlvo = c.alvo ? aparecer(f, c.inicio + 2) * (f < c.troca ? 1 : 0) : 0;
  return (
    <AbsoluteFill style={{ background: '#0b1220' }}>
      <Captura src={imagem} />
      {opDestaques > 0 && <Escurecer caixas={caixas} opacidade={opDestaques} />}
      {caixas.map((b, i) => <Contorno key={i} b={b} opacidade={opDestaques} />)}
      {c.realces.map((r, i) =>
        r.lupa ? (
          <Lupa key={i} src={c.depois} r={r} texto={r.rotulo} opacidade={opDestaques} />
        ) : (
          <RotuloDaCaixa key={i} b={caixas[i]} texto={r.rotulo} lado={r.lado} opacidade={opDestaques} />
        ),
      )}
      {c.alvo && opAlvo > 0 && (
        <>
          <Contorno b={caixaSaida(c.alvo.caixa, 6)} opacidade={opAlvo} />
          <Seta alvo={c.alvo} progresso={aparecer(f, c.inicio + 2, 8)} opacidade={opAlvo} />
        </>
      )}
      {c.arquivo && <NomeDoArquivo nome={c.arquivo} />}
      {!c.semPonteiro && <Ponteiro pos={posicaoPonteiro(cenas, f)} clique={clique} />}
      <Faixa atual={c.indice} legenda={c.legenda} />
    </AbsoluteFill>
  );
}
