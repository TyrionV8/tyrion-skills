# Modelo de evidência com Remotion

Modelo validado para transformar o fluxo de uma aplicação web num GIF anotado. Ele combina capturas reais em 1920×1080, setas e contornos nos controles, o ponteiro do sistema percorrendo o trajeto, o entorno escurecido no resultado, lupas para textos pequenos e uma faixa superior com as etapas.

Origem: evidência de exportação de uma história do NiaHub em 25/11/2026, com Remotion 4.0.373 e Chrome 157. Copiado para uma pasta nova e alimentado com as mesmas capturas, este modelo reproduziu os quadros da evidência original pixel a pixel.

## Peças

| Arquivo | Função |
|---|---|
| `roteiro-remotion.mjs` | Executa o roteiro no Chrome aberto com depuração remota (CDP, protocolo de depuração do Chrome) e grava capturas, o ponto de cada clique, a caixa do controle e as caixas a destacar. |
| `exemplo-roteiro.json` | Exemplo neutro do formato do roteiro. |
| `preparar.py` | Gera `src/dados.json` e copia as capturas e o cursor do tema do sistema para `public/`. |
| `src/linha.js` | Geometria (1600×900, faixa de 64 px) e linha do tempo (20 quadros por segundo). |
| `src/Evidencia.jsx` | Composição: captura, escurecimento, contornos, rótulos, lupas, seta, ponteiro e faixa de etapas. |
| `src/Root.jsx`, `src/index.jsx` | Registro da composição `Evidencia`. |
| `pranchas.py` | Gera pranchas de revisão com os quadros-chave de cada cena. |
| `exemplos/` | Recortes do resultado esperado. |

## Fluxo

```bash
# 0. Copia o modelo para a pasta de trabalho da evidência e ligue o Remotion.
#    Em vez de instalar, pode apontar node_modules para uma instalação existente.
cp -r <skill>/assets/modelo-remotion <evidencia>/remotion && cd <evidencia>/remotion && npm install
# 1. Abra um Chrome com depuração remota, deixe a aba da aplicação aberta e autenticada, e capture.
google-chrome --user-data-dir=/tmp/perfil-evidencia --remote-debugging-port=9333 --window-size=1920,1080 http://localhost:4200
CDP_PORTA=9333 node roteiro-remotion.mjs roteiro.json "$PWD/capturas"
# 2. Dados da composição. --ponteiro é a posição inicial da ponta, numa área vazia da primeira captura.
python3 -I preparar.py capturas/registros.json --titulo "História 1234 · Assunto" --ponteiro 700,1000
# 3. Quadros sem perdas. Com Chrome do sistema, nenhum navegador extra é baixado.
npx remotion render src/index.jsx Evidencia quadros-png --sequence --image-format=png --browser-executable=/opt/google/chrome/chrome
# 4. Revisão: pranchas por cena; leia também os resultados em tamanho real.
python3 -I pranchas.py quadros-png pranchas
# 5. GIF com uma paleta compartilhada por todos os quadros.
ffmpeg -framerate 20 -i quadros-png/element-%03d.png -filter_complex "[0:v]split[a][b];[a]palettegen=max_colors=256:stats_mode=full[p];[b][p]paletteuse=dither=none:diff_mode=rectangle" -loop 0 evidencia.gif
```

## Roteiro

O JSON tem `tema` (`escuro` ou `claro`, aplicado pela classe `dark` do `<html>`), `aba` (trecho da URL da aba a controlar) e `passos`:

| Passo | Efeito |
|---|---|
| `{"nav": url, "espera": ms}` | Navega, sem gerar cena. |
| `{"js": "expressão", "espera": ms}` | Executa na página, por exemplo para marcar um alvo com `data-evidencia` ou aumentar a fonte de uma tela. |
| `{"downloads": "/pasta"}` | Direciona os próximos downloads. Use uma pasta por download para não gerar `arquivo (1).txt`. |
| `{"foto": true, ...}` | Cena sem clique: captura e destaques. |
| `{"alvo": {"sel", "texto"?, "indice"?, "rotulo"}, ...}` | Cena com clique: captura antes, clique pelo CDP no centro do controle, captura depois. |

Toda cena leva `etapa` (nome curto da faixa), `legenda`, `pausa` (ms do resultado) e `realces`. Cada realce mede um elemento (`sel`, `texto`, `indice`), um trecho de texto da página (`textoNo`) ou a união de partes (`unir`). Ele leva `rotulo`, `lado` (`acima`, `abaixo` ou `direita`) e `lupa` (`true` para ampliar). Numa cena sem ação, como um arquivo baixado aberto numa aba, use `"semPonteiro": true` e `"arquivo": "nome.txt"`.

## Decisões visuais

- Saída de 1600×900 a 20 quadros por segundo. A faixa superior de 64 px mostra o título, as etapas (atual em amarelo, feitas em azul, próximas só com contorno) e a legenda `n/N`. A captura é reduzida proporcionalmente abaixo da faixa e centralizada, sem cobrir controles da aplicação.
- Amarelo `#facc15` para toda marcação: contorno de 3 px com folga de 5 px, rótulos em negrito de 17 px e seta com borda escura para aparecer em fundo claro ou escuro.
- Antes do clique, o contorno e a seta (saindo 170 px ao lado e 120 px abaixo, até a borda do contorno) aparecem com o rótulo do controle, e só então o ponteiro se move.
- O ponteiro é o cursor do tema do sistema, exportado com 48 px e desenhado com 40 px. O trajeto é suave, de 12 a 24 quadros conforme a distância. A ponta para no centro do controle por 6 quadros, o anel de clique dura 6 quadros e a tela troca 3 quadros depois do início do clique. Após o clique, o ponteiro fica no mesmo ponto até a próxima ação.
- No resultado, o entorno escurece (`rgba(2, 6, 23, 0.55)`) e as regiões destacadas mantêm a luminosidade original. A lupa amplia até 1,7× a própria captura, com conector e rótulo "(ampliado)". Ela fica abaixo da caixa na metade superior da tela e acima na metade inferior.
- Os destaques entram em 3 quadros. Cada quadro de escurecimento altera a tela inteira: com 8 quadros, o mesmo GIF de 36 s tinha 8,8 MB; com 3, ficou com 4,3 MB.

## O que a revisão ensinou

- Meça pelo texto (`textoNo`) quando o elemento ocupa a linha inteira, como um parágrafo alinhado à direita. Senão, o contorno fica muito maior que a mensagem.
- O roteiro afasta o mouse real antes da captura do resultado, para foco, hover ou dica não cobrirem o que mudou.
- Destaque também o contexto que prova a condição do teste, como a faixa que mostra a versão anterior ainda aberta na hora da segunda exportação.
- Numa tela sem ação, deixe a cena sem ponteiro e identifique o que está aberto, por exemplo o nome do arquivo baixado.
- Escolha o lado do rótulo para não cobrir títulos nem controles. `direita` funciona bem em linhas largas.
- Comece o ponteiro numa área vazia da primeira captura.
- Depois de abrir um `file://` na aba, volte à aplicação antes de repetir o roteiro, porque ele procura a aba pelo trecho da URL.
- Confira o GIF exportado, e não só os PNGs. Extraia quadros com `ffmpeg -vf "select='eq(n\,133)'"` e compare com os PNGs sem perdas: a diferença média deve ficar abaixo de 1 em 255.

## Exemplos

| Arquivo | Mostra |
|---|---|
| `exemplos/01-seta-contorno-e-ponteiro-antes-do-clique.png` | Contorno, seta e rótulo no controle, com a ponta do ponteiro no centro dele. |
| `exemplos/02-clique-marcado-no-controle.png` | Anel do clique sobre o controle. |
| `exemplos/03-resultado-escurecido-com-lupa-abaixo.png` | Resultado com entorno escurecido, contorno da mensagem e lupa abaixo. |
| `exemplos/04-lupa-acima-e-rotulo-lateral.png` | Lupa acima de uma faixa na parte de baixo da tela e rótulo à direita de um trecho. |
| `exemplos/05-tela-sem-acao-com-faixa-de-etapas.png` | Quadro inteiro: faixa de etapas, arquivo baixado sem ponteiro e nome do arquivo no rodapé. |
