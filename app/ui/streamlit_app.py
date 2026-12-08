"""Interface Streamlit + LangChain: `streamlit run app/ui/streamlit_app.py`."""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:  # permite `streamlit run` de qualquer diretório
    sys.path.insert(0, str(ROOT))

import pandas as pd
import streamlit as st

from app.core import data
from app.core import events as ev
from app.core import players as pl
from app.core import statsbomb_client as client
from app.core.config import get_settings
from app.core.exceptions import ATError, ConfigError
from app.core.prompts import NARRATION_STYLES
from app.ui import charts
from app.ui.agent import build_agent, perguntar
from app.ui.chains import build_llm, run_narration, run_summary
from app.ui.tools import event_rows

DEFAULT_MATCH = {"match_id": 8658, "competition_id": 43, "season_id": 3}  # final da Copa de 2018
STYLE_LABELS = {
    "formal": "Formal (técnico e objetivo)",
    "humoristico": "Humorístico (descontraído e criativo)",
    "tecnico": "Técnico (análise detalhada dos eventos)",
}
CATEGORIES = [c for c in ev.EVENT_CATEGORIES if c != "todos"]
EXAMPLE_QUESTIONS = ["Quem deu mais passes na partida?", "Qual jogador teve mais finalizações no primeiro tempo?"]
PROFILE_ROWS = (
    ("minutos_jogados", "gols", "assistencias", "finalizacoes", "passes", "desarmes"),
    ("precisao_passes_pct", "xg", "finalizacoes_no_alvo", "interceptacoes", "faltas_cometidas", "cartoes"),
)

st.set_page_config(page_title="AT: Análise de Partidas", page_icon="⚽", layout="wide")


# ---- dados: eventos, escalações, competições e partidas já ficam no lru_cache do core (sem cópia/pickle);
# aqui só se cacheiam resultados derivados.
@st.cache_data(show_spinner=False)
def match_info(match_id: int, competition_id: int | None, season_id: int | None) -> dict:
    return client.get_match_info(match_id, competition_id, season_id).to_dict()


@st.cache_data(show_spinner=False)
def key_events(match_id: int) -> pd.DataFrame:
    return pd.DataFrame([e.to_dict() for e in ev.extract_key_events(data.load_events(match_id))])


@st.cache_data(show_spinner=False)
def stats_table(match_id: int, period: int | None = None) -> pd.DataFrame:
    lineups = data.load_lineups(match_id) if period is None else None
    return pl.all_player_stats(data.load_events(match_id), period=period, lineups=lineups)


@st.cache_data(show_spinner=False)
def players(match_id: int) -> list[pl.PlayerRef]:
    return [p for p in pl.match_players(match_id) if p.played]


@st.cache_data(show_spinner=False)
def profile(match_id: int, name: str) -> dict:
    return pl.player_profile(match_id, name).to_dict()


@st.cache_data(show_spinner=False)
def comparison(match_id: int, a: str, b: str, period: int | None) -> dict:
    return pl.compare_players(data.load_events(match_id), a, b, period=period)


# ---- LLM e agente (recursos)
@st.cache_resource(show_spinner=False)
def llm():
    return build_llm(get_settings())


@st.cache_resource(show_spinner="Montando o agente...", max_entries=4)
def agent(match_id: int):
    return build_agent(match_id, llm=llm())


def llm_available() -> bool:
    try:
        get_settings().require_api_key()
        return True
    except ConfigError:
        return False


# ---- estado
def init_state() -> None:
    for key, value in DEFAULT_MATCH.items():
        st.session_state.setdefault(key, value)
    st.session_state.setdefault("thread_id", str(uuid.uuid4()))
    st.session_state.setdefault("chat", [])
    st.session_state.setdefault("results", {})


def select_match(match_id: int, competition_id: int | None, season_id: int | None) -> None:
    st.session_state.update(
        match_id=int(match_id),
        competition_id=competition_id,
        season_id=season_id,
        thread_id=str(uuid.uuid4()),
        chat=[],
    )


def sidebar() -> None:
    st.sidebar.header("Partida")
    modo = st.sidebar.radio("Selecionar por", ["Competição", "ID da partida"], horizontal=True)
    if modo == "Competição":
        try:
            comps = client.list_competitions()
        except ATError as e:
            st.sidebar.error(str(e))
            return
        names = sorted({c["competition_name"] for c in comps})
        default = names.index("FIFA World Cup") if "FIFA World Cup" in names else 0
        comp_name = st.sidebar.selectbox("Competição", names, index=default)
        seasons = [c for c in comps if c["competition_name"] == comp_name]
        season = st.sidebar.selectbox("Temporada", seasons, format_func=lambda c: c["season_name"])
        try:
            options = client.list_matches(season["competition_id"], season["season_id"])
        except ATError as e:
            st.sidebar.error(str(e))
            return
        match = st.sidebar.selectbox(
            "Partida",
            options,
            format_func=lambda m: f"{m['home_team']} x {m['away_team']}, {m['match_date']}",
        )
        if st.sidebar.button("Carregar", type="primary", width="stretch") and match:
            select_match(match["match_id"], season["competition_id"], season["season_id"])
    else:
        match_id = st.sidebar.number_input("ID da partida", min_value=1, value=DEFAULT_MATCH["match_id"], step=1)
        if st.sidebar.button("Carregar", type="primary", width="stretch"):
            select_match(match_id, None, None)

    st.sidebar.caption(f"Partida atual: **{st.session_state.match_id}**")
    if not llm_available():
        st.sidebar.warning("GROQ_API_KEY ausente: sumarização, narração e agente ficam desabilitados.")


# ---- abas
def tab_resumo(info: dict) -> None:
    c1, c2, c3 = st.columns([1, 1, 2])
    c1.metric(info["home_team"], info["home_score"])
    c2.metric(info["away_team"], info["away_score"])
    meta = [info.get(k) for k in ("competition", "season", "competition_stage", "match_date", "stadium")]
    c3.markdown("  \n".join(str(m) for m in meta if m) or f"Partida {info['match_id']}")
    if info.get("shootout"):
        st.info(f"Disputa de pênaltis: {info['scoreline']}")

    st.subheader("Eventos principais")
    key = key_events(info["match_id"])
    if key.empty:
        st.write("Nenhum evento principal registrado.")
    else:
        key["tempo"] = key["period"].map(ev.PERIOD_LABELS)
        view = key[["minute", "tempo", "team", "label", "player", "detail"]]
        view.columns = ["Min.", "Tempo", "Time", "Evento", "Jogador", "Detalhe"]
        st.dataframe(view, hide_index=True, width="stretch")

    st.subheader("Sumarização (LLM)")
    llm_button("summary", "Gerar sumarização", lambda: run_summary(llm(), **match_args()))


def tab_narracao() -> None:
    style = st.radio("Estilo", NARRATION_STYLES, format_func=STYLE_LABELS.get, horizontal=True)
    llm_button(f"narr_{style}", "Gerar narração", lambda: run_narration(llm(), style=style, **match_args()))


def tab_eventos(df: pd.DataFrame, info: dict) -> None:
    c1, c2, c3, c4 = st.columns(4)
    tipos = c1.multiselect("Tipo", CATEGORIES, default=["gols", "cartões"])
    time = c2.selectbox("Time", ["Todos", info["home_team"], info["away_team"]])
    periodos = sorted(int(p) for p in df["period"].dropna().unique())
    periodo = period_select(c3, periodos, key="ev_p")
    nomes = sorted(df["player"].dropna().unique())
    jogador = c4.selectbox("Jogador", ["Todos", *nomes])
    found = ev.filter_events(
        df,
        types=tipos or None,
        team=None if time == "Todos" else time,
        player=None if jogador == "Todos" else jogador,
        period=periodo,
    )
    st.caption(f"{len(found)} eventos")
    st.dataframe(pd.DataFrame(event_rows(found)), hide_index=True, width="stretch")


def _player_label(p: pl.PlayerRef) -> str:
    return f"{p.display_name} ({p.team}, #{p.jersey_number})" if p.jersey_number else f"{p.display_name} ({p.team})"


def period_select(container, periods=(1, 2), key: str | None = None) -> int | None:
    fmt = lambda p: "Jogo todo" if p is None else ev.PERIOD_LABELS.get(p, p)
    return container.selectbox("Período", [None, *periods], format_func=fmt, key=key)


def tab_jogadores(match_id: int) -> None:
    refs = players(match_id)
    st.subheader("Perfil do jogador")
    ref = st.selectbox("Jogador", refs, format_func=_player_label, key="perfil_jogador")
    if ref:
        perfil = profile(match_id, ref.name)
        s = perfil["stats"]
        st.caption(f"**{perfil['player_name']}**, {perfil['team']} · posições: {', '.join(perfil['positions']) or '-'}")
        for row in PROFILE_ROWS:
            for col, m in zip(st.columns(len(row)), row, strict=True):
                col.metric(charts.label(m), s[m])
        with st.expander("JSON do perfil"):
            st.json(perfil)

    st.subheader("Ranking")
    c1, c2, c3 = st.columns([2, 1, 1])
    metric = c1.selectbox("Métrica", pl.METRICS, format_func=charts.label)
    periodo = period_select(c2, key="rank_p")
    top_n = c3.slider("Top", 3, 20, 10)
    full = stats_table(match_id)
    table = full if periodo is None else stats_table(match_id, periodo)
    if table.empty or (table[metric] <= 0).all():
        st.write("Nenhum jogador com valor nessa métrica.")
    else:
        st.altair_chart(charts.bar_player_metric(table, metric, top_n), width="stretch")

    st.subheader("Todos os jogadores")
    charts.stats_table(full)


def tab_comparacao(match_id: int) -> None:
    st.caption("Comparação direta entre dois jogadores selecionados")
    refs = players(match_id)
    if len(refs) < 2:
        st.write("A partida não tem jogadores suficientes.")
        return
    c1, c2, c3 = st.columns([2, 2, 1])
    a = c1.selectbox("Jogador A", refs, format_func=_player_label, key="cmp_a")
    b = c2.selectbox("Jogador B", refs, index=1, format_func=_player_label, key="cmp_b")
    periodo = period_select(c3, key="cmp_p")
    if a.name == b.name:
        st.warning("Escolha dois jogadores diferentes.")
        return
    cmp = comparison(match_id, a.name, b.name, periodo)
    rows = [
        {
            "Métrica": charts.label(m),
            a.display_name: v["a"],
            b.display_name: v["b"],
            "Diferença (A − B)": v["diferenca"],
        }
        for m, v in cmp["metricas"].items()
    ]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.altair_chart(charts.compare_chart(cmp["metricas"], a.display_name, b.display_name), width="stretch")


def tab_agente(match_id: int) -> None:
    c1, c2 = st.columns([4, 1])
    c1.caption("Pergunte sobre a partida. O agente ReAct consulta as ferramentas e mostra o raciocínio.")
    if c2.button("Nova conversa", width="stretch"):
        st.session_state.update(thread_id=str(uuid.uuid4()), chat=[])
    if not llm_available():
        st.info("Defina GROQ_API_KEY no .env para usar o agente.")
        return

    examples = st.columns(len(EXAMPLE_QUESTIONS))
    pending = None
    for col, q in zip(examples, EXAMPLE_QUESTIONS, strict=True):
        if col.button(q, width="stretch"):
            pending = q

    for msg in st.session_state.chat:
        render_message(msg)

    pergunta = st.chat_input("Ex.: Quem fez mais desarmes no segundo tempo?") or pending
    if not pergunta:
        return
    user_msg = {"role": "user", "content": pergunta}
    st.session_state.chat.append(user_msg)
    render_message(user_msg)
    with st.chat_message("assistant"), st.spinner("Pensando..."):
        try:
            resposta = perguntar(agent(match_id), pergunta, st.session_state.thread_id)
        except ATError as e:
            st.error(str(e))
            return
    msg = {"role": "assistant", "content": resposta.texto, "passos": [p.__dict__ for p in resposta.passos]}
    st.session_state.chat.append(msg)
    st.rerun()


def render_message(msg: dict) -> None:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        passos = msg.get("passos")
        if passos:
            with st.expander(f"Raciocínio (ReAct): {len(passos)} passo(s)"):
                for i, p in enumerate(passos, start=1):
                    st.markdown(f"**{i}. Ação:** `{p['acao']}`")
                    st.json(p["entrada"])
                    st.markdown("**Observação:**")
                    st.code(p["observacao"][:2000], language="json")


# ---- helpers
def match_args() -> dict:
    s = st.session_state
    return {"match_id": s.match_id, "competition_id": s.competition_id, "season_id": s.season_id}


def llm_button(key: str, text: str, fn) -> None:
    """Botão que chama o LLM e guarda o resultado por partida, para não sumir nos reruns."""
    result_key = (st.session_state.match_id, key)
    if not llm_available():
        st.info("Defina GROQ_API_KEY no .env para usar esta função.")
        return
    if st.button(text, key=f"btn_{key}", type="primary"):
        with st.spinner("Gerando com o LLM..."):
            try:
                st.session_state.results[result_key] = fn()
            except ATError as e:
                st.error(str(e))
    if result_key in st.session_state.results:
        st.markdown(st.session_state.results[result_key])


# ---- página
def main() -> None:
    init_state()
    sidebar()
    s = st.session_state
    try:
        with st.spinner("Carregando eventos do StatsBomb..."):
            df = data.load_events(s.match_id)
        info = match_info(s.match_id, s.competition_id, s.season_id)
    except ATError as e:
        st.error(f"Não foi possível carregar a partida {s.match_id}: {e}")
        st.stop()

    st.title(f"⚽ {info['scoreline']}")
    abas = st.tabs(["Resumo", "Narração", "Eventos", "Jogadores", "Comparação", "Agente"])
    conteudos = [
        lambda: tab_resumo(info),
        tab_narracao,
        lambda: tab_eventos(df, info),
        lambda: tab_jogadores(s.match_id),
        lambda: tab_comparacao(s.match_id),
        lambda: tab_agente(s.match_id),
    ]
    for aba, conteudo in zip(abas, conteudos, strict=True):
        with aba:
            try:
                conteudo()
            except ATError as e:  # um erro numa aba não derruba as demais
                st.error(str(e))


main()
