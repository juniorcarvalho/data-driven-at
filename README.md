# AT: Análise de Partidas de Futebol

## Estrutura

```
dd-at/
├── app/
│   └── core/
│       ├── config.py            # Settings lidas do .env (chave do Groq verificada só quando usada)
│       ├── exceptions.py        # Exceções de domínio
│       ├── statsbomb_client.py  # Acesso ao statsbombpy, com cache em memória
│       ├── events.py            # Placar, eventos principais, linha do tempo e filtros
│       ├── players.py           # Busca de jogador, minutos, estatísticas, perfil, ranking e comparação
│       └── prompts.py           # Prompts de sumarização e dos três estilos de narração
├── Makefile
├── ruff.toml
├── requirements.txt
└── .env.example
```

## Configuração do ambiente

Desenvolvido e testado com Python 3.14.

```bash
make venv      # cria o .venv
make install   # instala requirements.txt e o ruff
make env       # cria o .env a partir do .env.example
```

Variáveis do `.env`:

| Variável          | Padrão                           | Uso                                  |
|-------------------|----------------------------------|--------------------------------------|
| `GROQ_API_KEY`    | (vazia)                          | Chave do Groq, exigida só pelo LLM   |
| `MODEL_NAME`      | `openai/gpt-oss-20b`             | Modelo                               |
| `GROQ_BASE_URL`   | `https://api.groq.com/openai/v1` | Endpoint compatível com OpenAI       |
| `LLM_TEMPERATURE` | `0.3`                            | Temperatura                          |

A camada de dados não usa o LLM, então funciona sem `GROQ_API_KEY`.

Lint e formatação:

```bash
make lint      # ruff check
make format    # ruff format
```

## Camada de dados (`app/core`)

### `statsbomb_client.py`

| Função | Retorno |
|---|---|
| `get_match_raw(match_id)` | Dados brutos da partida: `{"match_id", "events", "lineups"}`, serializáveis em JSON (NaN vira `None`) |
| `load_events(match_id)` | DataFrame de eventos, em ordem cronológica e com cache |
| `load_lineups(match_id)` | `{time: DataFrame}` com as escalações, com cache |
| `list_competitions()` | Competições e temporadas disponíveis |
| `list_matches(competition_id, season_id)` | Partidas de uma competição/temporada |
| `get_match_info(match_id, competition_id=None, season_id=None)` | `MatchInfo`: times, placar, disputa de pênaltis e, se informados competição e temporada, data, fase, estádio e árbitro |

ID inexistente ou erro HTTP lança `MatchNotFoundError`; falha de rede lança `ExternalServiceError`; ID inválido
lança `InvalidInputError`.

### `events.py`

- `compute_score(df)`: gols por time no tempo regulamentar e na prorrogação (chutes convertidos + gols contra).
- `compute_shootout(df)`: placar da disputa de pênaltis, ou `None` se não houve.
- `extract_key_events(df)`: gols (com indicação de pênalti), gols contra, assistências, cartões (amarelo, segundo
  amarelo, vermelho) e substituições, em ordem cronológica.
- `build_timeline(df, detail="basic" | "full")`: linhas de texto para o prompt. `full` acrescenta finalizações com
  resultado e xG, passes para finalização e faltas.
- `filter_events(df, types=None, team=None, player=None, period=None)`: filtra por categoria (`gols`, `cartões`,
  `finalizações`, `passes`, `faltas`, `substituições`, `todos`), time, jogador e período. Time e jogador aceitam
  parte do nome, sem acento e sem diferenciar maiúsculas.

### `players.py`

- `list_players(df, lineups)` e `resolve_player(query, players)`: busca por nome ou apelido, sem acento e sem
  diferenciar maiúsculas; aceita sobrenome ou parte do nome. Se não achar ou houver ambiguidade, lança
  `PlayerNotFoundError` com sugestões.
- `minutes_played(...)`: minutos em campo calculados a partir das posições na escalação.
- `player_stats(df, player, period=None, lineups=None)`: passes (total, completos, precisão), finalizações (total,
  no alvo, gols, xG), assistências, passes para finalização, desarmes (total, vencidos), interceptações, faltas
  (cometidas, sofridas), cartões e minutos jogados.
- `player_profile(match_id, player_query)`: nome, apelido, time, camisa, posições, minutos e estatísticas.
- `rank_players(df, metric, period=None, team=None, top_n=5)`: ranking por qualquer métrica de `METRICS`.
- `compare_players(df, a, b, period=None)`: estatísticas de dois jogadores lado a lado, com a diferença por métrica.

### `prompts.py`

- `SUMMARY_PROMPT`: sumarização em pt-BR baseada só nos fatos fornecidos, começando pelo placar.
- `NARRATION_PROMPTS` com três estilos: `formal` (técnico e objetivo), `humoristico` (descontraído e criativo) e
  `tecnico` (análise detalhada; usa a linha do tempo `full`).
- `get_narration_prompt(style)` e `format_match_context(info, key_events, timeline=None)`, que monta o contexto
  da partida em texto para o prompt.

## Exemplo

Partida de referência: **8658**, final da Copa do Mundo de 2018 (`competition_id=43`, `season_id=3`).

```python
from app.core import events as ev, players as pl, statsbomb_client as client

raw = client.get_match_raw(8658)
len(raw["events"])                      # 2978
list(raw["lineups"])                    # ['France', 'Croatia']

df = client.load_events(8658)
ev.compute_score(df)                    # {'France': 4, 'Croatia': 2}

info = client.get_match_info(8658, 43, 3)
info.competition_stage, info.stadium    # ('Final', 'Stadion Luzhniki')

ev.build_timeline(df)[0]
# "17' [1T] France — Gol contra: Mario Mandžukić (jogador do Croatia)"

p = pl.player_profile(8658, "mbappe")
p.player_name, p.positions, p.minutes_played
# ('Kylian Mbappé Lottin', ['Right Midfield', 'Right Center Forward'], 95)
p.stats.gols, p.stats.xg                # (1, 0.063)

pl.rank_players(df, "passes", top_n=3)
# [{'posicao': 1, 'jogador': 'Marcelo Brozović', 'time': 'Croatia', 'passes': 99},
#  {'posicao': 2, 'jogador': 'Luka Modrić', 'time': 'Croatia', 'passes': 77},
#  {'posicao': 3, 'jogador': 'Šime Vrsaljko', 'time': 'Croatia', 'passes': 74}]
```
