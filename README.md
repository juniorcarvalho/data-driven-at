# AT: Análise de Partidas de Futebol

## Descrição e objetivo

Aplicação de análise de partidas de futebol com os dados abertos do StatsBomb (`statsbombpy`), desenvolvida em duas
versões independentes que cobrem as mesmas funcionalidades:

- **FastAPI + LLM**: API que gera o perfil de jogadores, a sumarização e a narração das partidas.
- **Streamlit + LangChain**: interface interativa com filtros, gráficos, comparação de jogadores e um agente ReAct com
  ferramentas para responder perguntas sobre a partida.

Funcionalidades:

- **Perfil de jogador**: nome, time, posições, minutos jogados e estatísticas (passes, finalizações, desarmes, gols, xG etc.).
- **Sumarização de eventos**: os eventos principais (gols, assistências, cartões, substituições) viram um texto descritivo.
- **Narração personalizada**: nos estilos formal (técnico e objetivo), humorístico (descontraído e criativo) ou técnico
  (análise detalhada dos eventos).

O LLM é o `openai/gpt-oss-20b`, acessado pelo Groq via API compatível com OpenAI.

## Arquitetura

```mermaid
flowchart LR
    SB[StatsBomb<br/>dados abertos] --> CORE["app/core<br/>dados, eventos, jogadores, prompts"]
    CORE --> API["app/api<br/>FastAPI + SDK openai"]
    CORE --> UI["app/ui<br/>Streamlit + LangChain"]
    API --> LLM[(Groq<br/>gpt-oss-20b)]
    UI --> LLM
    UI --> AG["Agente ReAct<br/>6 tools + memória"]
```

`app/core` guarda só a camada de dados, as estatísticas determinísticas e os textos de prompt. `app/api` e `app/ui` não
importam um ao outro e cada um roda sozinho.

## Configuração e execução

Requisitos: Python 3.12+ (desenvolvido com Python 3.14) e uma chave do Groq.

```bash
make install   # cria o .venv e instala o requirements.txt (e o ruff)
make env       # cria o .env a partir do .env.example
```

Preencha a chave no `.env`:

```
GROQ_API_KEY=sua-chave
MODEL_NAME=openai/gpt-oss-20b
GROQ_BASE_URL=https://api.groq.com/openai/v1
LLM_TEMPERATURE=0.3
LLM_MAX_TOKENS=4096
```

Execute uma das versões, ou as duas:

```bash
make api   # FastAPI em http://127.0.0.1:8000 (documentação em /docs)
make ui    # Streamlit em http://localhost:8501
make dev   # API e Streamlit em paralelo
```

Outros alvos:

```bash
make help    # lista os alvos
make lint    # verifica o código com ruff
make format  # formata o código com ruff
```

Sem `GROQ_API_KEY`, o perfil de jogador, os filtros, os gráficos e a comparação continuam funcionando. Na API, os
endpoints que usam o LLM respondem 503.

## Endpoints da API

| Método | Rota | Descrição | LLM |
|---|---|---|---|
| POST / GET | `/match_summary` | placar, eventos principais e resumo em texto | sim |
| POST | `/player_profile` | perfil e estatísticas do jogador na partida | não |
| POST | `/match_narrative` | narração em `formal`, `humoristico` ou `tecnico` | sim |
| GET | `/matches/{id}/raw` | dados brutos (eventos e escalações); `?limit=` | não |
| GET | `/matches/{id}/players` | jogadores da partida | não |
| GET | `/competitions`, `/matches?competition_id=&season_id=` | seleção de partida | não |
| GET | `/health` | verificação | não |

Erros, todos no formato `{"detail": ..., "suggestions": [...]}`: 404 (partida ou jogador não encontrado, com `suggestions`), 422 (entrada inválida) e 503 (LLM, StatsBomb ou chave
indisponível).

## Tools do agente

| Tool | Para que serve |
|---|---|
| `consultar_eventos` | filtra eventos por tipo (gols, cartões, finalizações, passes, faltas, substituições), jogador, time e período |
| `ranking_jogadores` | top N por métrica ("quem deu mais passes?") |
| `comparar_jogadores` | estatísticas lado a lado de dois jogadores |
| `perfil_jogador` | perfil completo de um jogador |
| `resumo_partida` | placar e eventos principais (sem LLM) |
| `listar_jogadores` | nomes completos, para resolver nomes ambíguos |

As tools devolvem `ERRO: ...` com sugestões quando o nome não é encontrado, e o agente tenta de novo.

## Exemplos de entrada e saída

Os exemplos usam a partida **8658**, final da Copa do Mundo de 2018 (França 4 x 2 Croácia). Os textos do LLM foram
gerados nesta aplicação e variam a cada execução. Para regenerar todos os exemplos (com o LLM real), rode
`make exemplos`, que grava `docs/exemplos.md`.

### Dados brutos da partida

```python
from app.core.statsbomb_client import get_match_raw

raw = get_match_raw(8658)
raw.keys()            # dict_keys(['match_id', 'total_events', 'events', 'lineups'])
raw["total_events"]   # 2978
list(raw["lineups"])  # ['France', 'Croatia']
```

Pela API: `curl "http://127.0.0.1:8000/matches/8658/raw?limit=10"`.

### Sumarização (`POST /match_summary`)

```bash
curl -X POST http://127.0.0.1:8000/match_summary \
  -H "Content-Type: application/json" -d '{"match_id": 8658}'
```

```json
{
  "match_id": 8658,
  "home_team": "France",
  "away_team": "Croatia",
  "score": {"France": 4, "Croatia": 2},
  "scoreline": "France 4 x 2 Croatia",
  "shootout": null,
  "key_events": [
    {"minute": 17, "second": 56, "period": 1, "team": "France", "player": "Mario Mandžukić",
     "kind": "own_goal", "label": "Gol contra", "detail": "jogador do Croatia marcou contra; o gol conta para o France"},
    {"minute": 27, "second": 53, "period": 1, "team": "Croatia", "player": "Ivan Perišić",
     "kind": "goal", "label": "Gol", "detail": ""}
  ],
  "summary": "A França venceu a Croácia por 4 a 2. Na primeira metade, a França abriu com um gol contra de Mario Mandžukić aos 17 minutos, seguido de um cartão amarelo a N'Golo Kanté aos 26. [...] No segundo tempo, Paul Pogba marcou aos 58, enquanto Kylian Mbappé Lottin completou a vitória aos 64, com assistência de Lucas Hernández Pi. A Croácia reduziu a diferença com o gol de Mario Mandžukić aos 68, mas não conseguiu mais marcar. [...]"
}
```

(`key_events` recortado.)

### Perfil de jogador (`POST /player_profile`)

O nome aceita apelido, sobrenome ou grafia sem acento.

```bash
curl -X POST http://127.0.0.1:8000/player_profile \
  -H "Content-Type: application/json" -d '{"match_id": 8658, "player_name": "Mbappé"}'
```

```json
{
  "match_id": 8658,
  "player_name": "Kylian Mbappé Lottin",
  "nickname": "Kylian Mbappé",
  "team": "France",
  "jersey_number": 10,
  "positions": ["Right Midfield", "Right Center Forward"],
  "minutes_played": 95,
  "stats": {
    "passes": 16, "passes_completos": 8, "precisao_passes_pct": 50.0,
    "finalizacoes": 2, "finalizacoes_no_alvo": 2, "gols": 1, "xg": 0.063,
    "assistencias": 0, "passes_para_finalizacao": 0,
    "desarmes": 1, "desarmes_vencidos": 1, "interceptacoes": 0,
    "faltas_cometidas": 0, "faltas_sofridas": 1, "cartoes": 0, "minutos_jogados": 95
  }
}
```

Nome não encontrado (404), com sugestões:

```json
{"detail": "Jogador 'Mbape' não encontrado nesta partida.", "suggestions": ["Kylian Mbappé Lottin"]}
```

### Narração personalizada (`POST /match_narrative`)

`style` aceita `formal`, `humoristico` ou `tecnico`. Outro valor responde 422.

```bash
curl -X POST http://127.0.0.1:8000/match_narrative \
  -H "Content-Type: application/json" -d '{"match_id": 8658, "style": "formal"}'
```

```json
{
  "match_id": 8658,
  "style": "formal",
  "scoreline": "France 4 x 2 Croatia",
  "narration": "No primeiro tempo, o jogo se abriu com um gol contra de Mario Mandžukić aos 17 minutos, colocando a França na frente. Aos 26 minutos, N’Golo Kanté recebeu cartão amarelo por falta. Em seguida, aos 27 minutos, Domagoj Vida assistiu Ivan Perišić, que marcou o gol da Croácia, igualando o placar. [...]"
}
```

Trecho com `"style": "humoristico"`:

> A virada da partida veio aos 37', quando Antoine Griezmann, com a precisão de um dentista, converteu um pênalti que
> selou a vantagem francesa. [...] aos 54', N'Golo Kanté saiu e Steven N'Kemboanza Mike Christopher Nzonzi entrou,
> trazendo um nome que, de longe, parece um título de novela.

### Interface Streamlit e agente ReAct

Na barra lateral, escolha a partida por competição → temporada → partida, ou digite o ID. As abas são:

- **Resumo**: placar, eventos principais e o botão "Gerar sumarização".
- **Narração**: escolha do estilo e o botão "Gerar narração".
- **Eventos**: filtros por tipo (ex.: apenas gols ou cartões), time, período e jogador.
- **Jogadores**: perfil, gráfico de ranking por métrica e tabela com todos os jogadores.
- **Comparação**: dois jogadores lado a lado, em tabela e gráfico.
- **Agente**: chat com o agente ReAct.

Perguntas ao agente e as ferramentas que ele chamou:

| Pergunta | Ferramenta (ação) | Resposta |
|---|---|---|
| Quem deu mais passes na partida? | `ranking_jogadores(metrica="passes")` | Marcelo Brozović (Croácia) deu mais passes na partida, com 99 passes. |
| Qual jogador teve mais finalizações no primeiro tempo? | `ranking_jogadores(metrica="finalizacoes", periodo=1)` | Domagoj Vida (Croácia) e Ivan Perišić (Croácia) foram os que mais finalizaram no primeiro tempo, com 2 finalizações cada. |
| Compare Griezmann e Modrić | `comparar_jogadores(jogador_a="Griezmann", jogador_b="Modrić")` | Tabela com as métricas dos dois. Griezmann teve mais finalizações e marcou um gol, mas Modrić dominou em passes, precisão e controle de jogo. |

## Limitações

- Os dados abertos do StatsBomb cobrem só algumas competições e partidas.
- O LLM pode errar o estilo ou omitir eventos; o `gpt-oss-20b` gasta parte do limite de tokens com raciocínio (por isso `LLM_MAX_TOKENS` vale 4096 por padrão, dentro do limite de 8000 tokens por minuto do plano gratuito).
- O plano gratuito do Groq tem rate limit; nesse caso a API responde 503.
- A memória do agente fica em RAM (`InMemorySaver`) e some ao reiniciar o Streamlit.
