---
name: me-localizar
description: Mostra em um cartão curto onde a pessoa parou em um assunto espalhado por várias conversas do Codex, Claude Code e Antigravity, o que depende dela, o que falta, como chegou até ali e o que fazer em seguida. Use quando perguntar onde parou, pedir para se situar ou se localizar em um projeto, ou não lembrar em qual conversa tratou de algo.
---

# Me localizar

Quem pede isto esqueceu o assunto e quer voltar a ele em menos de um minuto de leitura.
A resposta é um cartão curto. A investigação fica com você.

## 1. Investigar

Leia só. Não corrija, não envie e não rode testes do projeto nesta etapa.

1. Busque com `scripts/historicos.py buscar 'assunto'`, a partir da pasta desta skill.
   Comandos, fontes e limites: [operacao.md](references/operacao.md). A conversa em que a
   ideia nasceu pode ser anterior ao nome: busque também pelas palavras da ideia.
2. Nas conversas principais, leia os pedidos da pessoa e o **fim** da conversa. O ponto
   de parada costuma estar na última resposta, não no trecho que contém o termo.
3. Confira a situação atual do que o cartão for afirmar. Exemplo: um documento diz
   "falta enviar", mas o Git mostra que já foi enviado. Vale o que você conferiu.
4. Veja se outra conversa está mexendo no assunto agora. Se estiver, o cartão diz isso.

Não contam como avanço: listagem de pastas, citação do assunto em outra conversa,
revisão automática, cópia de conversa e pedidos anteriores de localização.

## 2. Montar o cartão

Preencha os campos e deixe `scripts/cartao.py` montar. Ele fixa a ordem e a aparência e
recusa texto longo, códigos e caminhos. Se recusar, **reescreva mais simples**; não
contorne o programa nem monte o cartão à mão.

```bash
python3 scripts/cartao.py --formato texto <<'JSON'
{
  "assunto": "Horta automática",
  "estado": "Regando sozinha; conferido em 03/05",
  "tom": "tranquilo",
  "resumo": "Sistema que rega os vasos da varanda pela umidade da terra. Você parou em 03/05, sem nada pela metade.",
  "decisao": {
    "pergunta": "regar à noite ou de manhã?",
    "motivo": "Hoje rega à noite, e em 28/04 você disse que o barulho da bomba incomoda."
  },
  "falta": [
    {"item": "Falta trocar o sensor do vaso maior", "precisa": "Precisa da peça nova na mão.", "icone": "plant"}
  ],
  "historia": [
    {"data": "10/04", "fato": "Você quis parar de perder plantas quando viaja.",
     "sessao": "Ideias para a varanda", "origem": "Codex"},
    {"data": "18/04", "fato": "Um vaso encharcou, e você pediu um limite de água por dia.",
     "sessao": "Montar a rega automática", "origem": "Antigravity"},
    {"data": "03/05", "fato": "Você aprovou o funcionamento depois de uma semana de uso.",
     "sessao": "Revisar a rega", "origem": "Claude"}
  ],
  "sugestoes": [
    {"acao": "Atualizar as instruções, que ainda citam a bomba antiga",
     "porque": "Outro agente pode seguir isso e ligar a peça errada.", "quem": "agente"},
    {"acao": "Fotografar os fios antes de trocar o sensor",
     "porque": "Ajuda a religar tudo no lugar certo.", "quem": "pessoa"}
  ]
}
JSON
```

**Claude com a ferramenta de desenho `show_widget`:** use `--formato visual` e passe a
saída inteira como conteúdo do desenho, sem alterar. Não repita o cartão em texto.

**Codex, Antigravity e terminal:** use `--formato texto` e cole a saída como está.

### Como escrever os campos

| Campo | Escreva | Evite |
|---|---|---|
| `estado` | "Publicado; testes passaram em 09/11" | "Funcionando", se você não conferiu agora |
| `resumo` | O que é, para que serve e onde parou | Nome de motor, versão ou ramo do Git |
| `decisao` | Uma escolha que só a pessoa pode fazer | "Recomendo começar por…"; isso não é decisão |
| `falta` | O que falta e o que é preciso para resolver | Lista de tudo que daria para melhorar |
| `historia` | O que a pessoa quis, sentiu ou decidiu, com as palavras dela | O que o agente executou, commits, contagens |
| `sessao` | O campo `titulo` da busca, copiado sem alterar | Título traduzido, resumido ou inventado |
| `sugestoes` | Uma ação concreta e o motivo de fazer agora | "Continuar o desenvolvimento", "revisar pendências" |
| `origem` | Onde a conversa aconteceu: Codex, Claude ou Antigravity | A origem de quem só citou o assunto depois |

- Cada frase precisa fazer sentido para quem esqueceu o assunto. Troque o nome interno
  pelo que ele significa: "a aparência que você escolheu", não "a opção 23".
- Uma ideia por frase. Sem ressalvas de auditoria, como "a conversa registra que".
- Cada momento leva a sessão em que ele **aconteceu**; confira a data da mensagem. Preencha
  todos por inteiro, em ordem de data: o programa junta os da mesma conversa. Sem
  título no aplicativo, escreva `sem título: "início do primeiro pedido"`.
- `sugestoes` traz de uma a três ações, a mais recomendada primeiro. Diga por que fazer
  **agora**, sem repetir `falta` nem `decisao`. Prefira correções pequenas que você pode
  fazer (`agente`) e o que só a pessoa destrava (`pessoa`). Cada uma vira uma autorização
  se ela responder o número; escreva exatamente o que será feito. Se outra conversa já
  estiver mexendo no assunto, não sugira o mesmo trabalho em paralelo. Se nada falta,
  sugira deixar como está.
- Sem decisão pendente, omita `decisao`. Não invente uma para preencher o espaço.
- Proposta de agente que a pessoa não aceitou não é pendência.

Compare a mesma pendência escrita de dois jeitos:

- Ruim: "Realizar conferência independente das 6 correções do módulo de irrigação antes de gerar novo pacote."
- Bom: "Falta conferir se a água para na hora certa. Precisa de um dia de uso."

## 3. Depois do cartão

Escreva no máximo duas linhas, só as que se aplicarem:

1. **Continuar em:** o nome e a origem de uma única sessão, com o link ou comando do campo
   `abrir`. No Claude, prefira o link da ferramenta de sessões. No Antigravity não há link:
   diga para procurar pelo nome no histórico.
2. **Aviso**, se uma falha na busca puder mudar a conclusão, ou se existir outro assunto
   com o mesmo nome. Uma frase.

Trechos, códigos, demais conversas e limitações só aparecem se a pessoa pedir. Guarde as
referências para responder sem investigar de novo.

## 4. Quando a pessoa escolher uma sugestão

O número ou um "pode" vale para aquela sugestão, como foi escrita, e só para ela. Corrigir
documento não autoriza mexer em código, fazer commit ou enviar ao GitHub.

- **Você pode fazer:** confira o estado, faça e verifique.
- **Depende da pessoa:** conduza. Abra o que ela precisa ver ou dê o comando explicado, e
  diga o que observar.

Responda em poucas linhas o que mudou e termine com a próxima sugestão. Uma por vez.

## Outras perguntas

- **"Onde conversamos sobre isso?"** A resposta é a lista, sem cartão: até cinco conversas,
  da principal para as demais, cada uma com nome, origem, data, uma frase sobre o que
  aconteceu e como abrir.
- **Dois assuntos com o mesmo nome:** use o que combina com o pedido e cite o outro no
  aviso. Se não der para saber, pergunte qual é antes de montar o cartão.
- **Nada encontrado:** diga onde procurou e peça outra palavra que a pessoa lembre.
