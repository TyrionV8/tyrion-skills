import React from 'react';
import { Composition } from 'remotion';
import { DURACAO, Evidencia } from './Evidencia.jsx';
import { FPS, H, W } from './linha.js';

export function Root() {
  return <Composition id="Evidencia" component={Evidencia} durationInFrames={DURACAO} fps={FPS} width={W} height={H} />;
}
