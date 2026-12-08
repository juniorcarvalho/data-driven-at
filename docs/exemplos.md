# Exemplos de entrada e saída

Gerado por `scripts/gerar_exemplos.py` na partida **8658** (final da Copa de 2018) com o modelo `openai/gpt-oss-20b`. Os textos do LLM variam a cada execução.

## 1. Dados brutos (`get_match_raw`)

```json
{
  "match_id": 8658,
  "total_events": 2978,
  "events (2 primeiros, recortados)": [
    {
      "minute": 0,
      "player": null,
      "team": "France",
      "type": "Starting XI"
    },
    {
      "minute": 0,
      "player": null,
      "team": "Croatia",
      "type": "Starting XI"
    }
  ],
  "lineups": {
    "France": 23,
    "Croatia": 22
  }
}
```

## 2. Sumarização (FastAPI + SDK openai)

`POST /match_summary` com `{"match_id": 8658}`. Placar: **France 4 x 2 Croatia**.

Eventos principais (primeiros 8):

```
17' [1T] France — Gol contra: Mario Mandžukić (jogador do Croatia marcou contra; o gol conta para o France)
26' [1T] France — Cartão amarelo: N'Golo Kanté (falta)
27' [1T] Croatia — Assistência: Domagoj Vida (para o gol de Ivan Perišić)
27' [1T] Croatia — Gol: Ivan Perišić
37' [1T] France — Gol: Antoine Griezmann (pênalti)
54' [2T] France — Substituição: N'Golo Kanté (entra Steven N'Kemboanza Mike Christopher Nzonzi)
58' [2T] France — Gol: Paul Pogba
64' [2T] France — Assistência: Lucas Hernández Pi (para o gol de Kylian Mbappé Lottin)
```

```
O a França venceu a a Croácia por 4 a 2. Os gols foram: 17' Gol contra de Mario Mandžukić (para a França); 27' Ivan Perišić (assistência de Domagoj Vida); 37' Antoine Griezmann (pênalti); 58' Paul Pogba; 64' Kylian Mbappé Lottin (assistência de Lucas Hernández Pi); 68' Mario Mandžukić. As cartas: 26' Cartão amarelo a N'Golo Kanté; 91' Cartão amarelo a Šime Vrsaljko.
```

## 3. Perfil de jogador

`POST /player_profile` com `"player_name": "Kylian Mbappé Lottin"`.

```json
{
  "match_id": 8658,
  "player_name": "Kylian Mbappé Lottin",
  "nickname": "Kylian Mbappé",
  "team": "France",
  "jersey_number": 10,
  "positions": [
    "Right Midfield",
    "Right Center Forward"
  ],
  "minutes_played": 95,
  "stats": {
    "passes": 16,
    "passes_completos": 8,
    "precisao_passes_pct": 50.0,
    "finalizacoes": 2,
    "finalizacoes_no_alvo": 2,
    "gols": 1,
    "xg": 0.063,
    "assistencias": 0,
    "passes_para_finalizacao": 0,
    "desarmes": 1,
    "desarmes_vencidos": 1,
    "interceptacoes": 0,
    "faltas_cometidas": 0,
    "faltas_sofridas": 1,
    "cartoes": 0,
    "minutos_jogados": 95
  }
}
```

## 4. Narração nos três estilos (FastAPI)

### formal

```
O jogo entre a França e a Croácia iniciou com um gol contra de Mario Mandžukić aos 17 minutos, beneficiando a França. Aos 26 minutos, N'Golo Kanté recebeu um cartão amarelo por falta. No minuto 27, Domagoj Vida assistiu Ivan Perišić, que marcou para a Croácia.

A França ampliou aos 37 minutos com um gol de Antoine Griezmann, marcado de pênalti. No segundo tempo, aos 54 minutos, Kanté foi substituído por Steven N'Kemboanza Mike Christopher Nzonzi. Quatro minutos depois, Paul Pogba marcou para a França. No minuto 64, Lucas Hernández Pi assistiu Kylian Mbappé Lottin, que marcou, completando a sequência de gols da França.

A Croácia respondeu aos 68 minutos com um gol de Mario Mandžukić. No minuto 70, Ante Rebić foi substituído por Andrej Kramarić. Dois minutos depois, a França substituiu Blaise Matuidi por Corentin Tolisso. No minuto 80, Ivan Strinić foi substituído por Marko Pjaca, e a França substituiu Olivier Giroud por Nabil Fekir.

O jogo terminou com um cartão amarelo para Šime Vrsaljko aos 91 minutos. O placar final foi a França 4 x 2 a Croácia, com um total de seis gols marcados.
```

### humoristico

```
Quando o apito ecoou, a França já estava na pista de dança, mas o primeiro passo foi um passo de dança de Mario Mandžukić, que, sem querer, deu um “gol contra” que fez a França ganhar o primeiro ponto. N'Golo Kanté, que parecia ter visto um fantasma, recebeu o cartão amarelo na 26ª. Em seguida, Domagoj Vida, com a habilidade de um maestro, fez a assistência perfeita para Ivan Perišić, que marcou o segundo gol da Croácia. A França não ficou de fora: Antoine Griezmann, com a precisão de um dentista, converteu um pênalti na 37ª.

Na metade do segundo tempo, a França trocou o ritmo: Kanté foi para o banco e Steven N'Kemboanza Mike Christopher Nzonzi entrou para dar um toque de frescor. Pouco depois, Paul Pogba, com a elegância de um bailarino, marcou o terceiro gol da França. Lucas Hernández Pi, com a visão de um diretor de cinema, assistiu Kylian Mbappé Lottin, que, como um foguete, cruzou a linha de gol na 64ª.

Mas a Croácia não se deu por vencida: Mario Mandžukić, agora em posição de atacante, marcou o primeiro gol da Croácia na 68ª. Ante Rebić trocou de lugar por Andrej Kramarić, enquanto a França trocou Matuidi por Corentin Tolisso, mantendo a energia alta.

No final, a Croácia fez mais uma troca: Ivan Strinić saiu e Marko Pjaca entrou, enquanto a França trocou Olivier Giroud por Nabil Fekir, buscando aquele toque de magia. No último minuto, Šime Vrsaljko recebeu um cartão amarelo por falta, encerrando a partida que terminou com a França vencendo 4 a 2.
```

### tecnico

```
**Placar e contexto**  
A França venceu a Croácia por 4 a 2. O primeiro gol foi um gol contra de Mario Mandžukić, que favoreceu
```

## 5. Versão LangChain (chains `prompt | llm | parser`)

### Sumarização

```
A França venceu a Croácia por 4 a 2. Os destaques foram o gol próprio de Mario Mandžukić aos 17', o gol de Ivan Perišić aos 27' (assistência de Domagoj Vida), o pênalti de Antoine Griezmann aos 37', o gol de Paul Pogba aos 58', o gol de Kylian Mbappé Lottin aos 64' (assistência de Lucas Hernández Pi) e o gol de Mario Mandžukić aos 68'. Cartões amarelos: N'Golo Kanté aos 26' e Šime Vrsaljko aos 91'.
```

### Narração humorística

```
O jogo começou com um toque de ironia quando Mario Mandžukić, em vez de marcar para a Croácia, deu um gol contra que já colocou a França na frente. Depois, Kanté recebeu um amarelo por falta, mas não se deixou abater. Vida, com a elegância de um maestro, assistiu a Perišić, que marcou para a Croácia. A França, porém, não ficou de braços cruzados: Griezmann, com a precisão de um arquiteto, converteu um pênalti que deixou o estádio em festa.

Na metade do segundo tempo, Kanté trocou o campo por Steven N'Kemboanza Mike Christopher Nzonzi, e a França continuou a dominar. Pogba, com a força de um touro, marcou. Lucas Hernández Pi, com a visão de um diretor de cinema, assistiu Mbappé Lottin, que, como um foguete, cruzou a linha de gol. O público estava em êxtase.

Mas a Croácia não ficou de fora: Mandžukić, agora em nome da Croácia, marcou. Rebić saiu, e Kramarić entrou, trazendo energia. Matuidi foi substituído por Tolisso, enquanto Strinić trocou o campo por Pjaca. Giroud, cansado, deu lugar a Fekir, que tentou dar um toque de magia.

No final, Vrsaljko recebeu um amarelo por falta, mas a França saiu vitoriosa com 4 a 2. Foi um espetáculo de gols, trocas e, claro, humor no ar.
```

## 6. Comparação Griezmann × Modrić

```json
{
  "jogador_a": "Antoine Griezmann",
  "jogador_b": "Luka Modrić",
  "periodo": null,
  "metricas": {
    "passes": {
      "a": 27,
      "b": 77,
      "diferenca": -50
    },
    "passes_completos": {
      "a": 18,
      "b": 66,
      "diferenca": -48
    },
    "precisao_passes_pct": {
      "a": 66.7,
      "b": 85.7,
      "diferenca": -19.0
    },
    "finalizacoes": {
      "a": 2,
      "b": 0,
      "diferenca": 2
    },
    "finalizacoes_no_alvo": {
      "a": 2,
      "b": 0,
      "diferenca": 2
    },
    "gols": {
      "a": 1,
      "b": 0,
      "diferenca": 1
    },
    "xg": {
      "a": 0.817,
      "b": 0.0,
      "diferenca": 0.817
    },
    "assistencias": {
      "a": 0,
      "b": 0,
      "diferenca": 0
    },
    "passes_para_finalizacao": {
      "a": 1,
      "b": 3,
      "diferenca": -2
    },
    "desarmes": {
      "a": 2,
      "b": 0,
      "diferenca": 2
    },
    "desarmes_vencidos": {
      "a": 2,
      "b": 0,
      "diferenca": 2
    },
    "interceptacoes": {
      "a": 0,
      "b": 1,
      "diferenca": -1
    },
    "faltas_cometidas": {
      "a": 0,
      "b": 2,
      "diferenca": -2
    },
    "faltas_sofridas": {
      "a": 2,
      "b": 3,
      "diferenca": -1
    },
    "cartoes": {
      "a": 0,
      "b": 0,
      "diferenca": 0
    }
  }
}
```

## 7. Agente ReAct (Streamlit)

**Pergunta:** Quem deu mais passes na partida?

Rastro ReAct:

```
Ação: ranking_jogadores({"metrica": "passes", "top_n": 1})
Observação: {"metrica":"passes","periodo":null,"ranking":[{"posicao":1,"jogador":"Marcelo Brozović","time":"Croatia","passes":99,"empatado":false}]}
```

**Resposta:** Marcelo Brozović (Croácia) deu mais passes na partida, com 99 passes.

**Pergunta:** Qual jogador teve mais finalizações no primeiro tempo?

Rastro ReAct:

```
Ação: ranking_jogadores({"metrica": "finalizacoes", "periodo": 1, "top_n": 1})
Observação: {"metrica":"finalizacoes","periodo":1,"ranking":[{"posicao":1,"jogador":"Domagoj Vida","time":"Croatia","finalizacoes":2,"empatado":true},{"posicao":1,"jogador":"Ivan Perišić","time":"Croatia","finalizacoes":2,"empatado":true}]}
```

**Resposta:** Domagoj Vida e Ivan Perišić, ambos com 2 finalizações no primeiro tempo.
