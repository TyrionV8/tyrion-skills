# Busca nos históricos

`scripts/historicos.py` procura nas conversas do Codex, Claude Code e Antigravity deste
computador. Só lê: não cria índice, não copia conversas e não altera os históricos. Precisa
de Python 3.9+, `grep` e `zstd`, já presentes no Linux Mint.

A saída é JSON (formato de dados estruturados) para o agente. Não a mostre à pessoa.

## Comandos

Execute a partir da pasta da skill. Os históricos são procurados em
`~/repos/agentes/.sessions`; para outra base, passe `--base '/pasta'` antes do subcomando.

```bash
# Procura o assunto nos três aplicativos. --termo acrescenta outra grafia ou nome.
python3 scripts/historicos.py buscar 'Projeto Exemplo' --termo 'projeto-exemplo' --limite 8

# Uma fonte por vez; as três podem rodar em paralelo.
python3 scripts/historicos.py buscar 'Projeto Exemplo' --provedor claude

# Lê uma mensagem encontrada e as vizinhas. Use "arquivo" e "linha" da referência.
python3 scripts/historicos.py ler --provedor claude \
  --arquivo '/caminho/devolvido/pela/busca.jsonl' --linha 42 --antes 1 --depois 3

# O mesmo para uma referência do banco do Codex. Use "sessao" e "item".
python3 scripts/historicos.py ler --provedor codex \
  --sessao 'identificador-da-sessao' --item 'identificador-da-mensagem'

# Mostra quais fontes existem e quantos arquivos cada uma tem.
python3 scripts/historicos.py inventariar
```

## Como ler o resultado

- **Ordem:** primeiro as conversas com título; entre elas, as que têm mais mensagens da
  pessoa citando o assunto. Uma conversa importante pode citar pouco o nome; confira
  também as de baixo.
- **`titulo`:** o nome visto no aplicativo. Continuações do Codex são reunidas na conversa
  original. Sem título, vem `primeiro_pedido`; no Antigravity, costuma ser uma execução pelo
  terminal iniciada por outro agente, e não uma conversa da pessoa.
- **`evidencias`:** a primeira ocorrência e as quatro últimas de cada conversa. A última
  ocorrência do termo não é o fim da conversa; use `ler` com `--depois` maior.
- **`abrir`:** link ou comando para retomar. Vem vazio quando o programa não sabe abrir.
- **`sessoes_automaticas_ignoradas`:** revisões automáticas e subagentes.
- **`limitacoes`:** se disser que arquivos não foram pesquisados, a busca está incompleta.
  Resolva ou avise; ausência de resultado, nesse caso, não prova nada.

## O que ele não alcança

- ChatGPT e conversas comuns do claude.ai, que ficam nas contas web.
- Conversas do Antigravity que só existem em formato binário, sem transcrição em texto.
- Conversas antigas do Claude Code já apagadas. Os pedidos podem restar em
  `claude/history.jsonl`, sem as respostas.
- Sinônimos e grafias diferentes: a busca é literal. Informe as variações com `--termo`.
- Mensagens dos últimos instantes no banco do Codex. O programa compensa lendo também os
  arquivos das conversas.
