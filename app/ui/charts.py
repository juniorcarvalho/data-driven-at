"""Gráficos (Altair) e tabelas da interface."""

from __future__ import annotations

from typing import Any

import altair as alt
import pandas as pd
import streamlit as st

from app.core.players import top_rows

METRIC_LABELS = {
    "passes": "Passes",
    "passes_completos": "Passes completos",
    "precisao_passes_pct": "Precisão de passes (%)",
    "finalizacoes": "Finalizações",
    "finalizacoes_no_alvo": "Finalizações no alvo",
    "gols": "Gols",
    "xg": "xG",
    "assistencias": "Assistências",
    "passes_para_finalizacao": "Passes para finalização",
    "desarmes": "Desarmes",
    "desarmes_vencidos": "Desarmes vencidos",
    "interceptacoes": "Interceptações",
    "faltas_cometidas": "Faltas cometidas",
    "faltas_sofridas": "Faltas sofridas",
    "cartoes": "Cartões",
    "minutos_jogados": "Minutos jogados",
}

# Métricas de contagem, na mesma escala, para o gráfico de comparação.
COMPARE_METRICS = [
    "passes",
    "passes_completos",
    "finalizacoes",
    "finalizacoes_no_alvo",
    "gols",
    "assistencias",
    "passes_para_finalizacao",
    "desarmes",
    "interceptacoes",
    "faltas_cometidas",
    "faltas_sofridas",
]


def label(metric: str) -> str:
    return METRIC_LABELS.get(metric, metric)


def bar_player_metric(df_stats: pd.DataFrame, metric: str, top_n: int = 10) -> alt.Chart:
    data = top_rows(df_stats, metric, top_n)
    return (
        alt.Chart(data)
        .mark_bar()
        .encode(
            x=alt.X(f"{metric}:Q", title=label(metric)),
            y=alt.Y("player:N", sort="-x", title=None),
            color=alt.Color("team:N", title="Time"),
            tooltip=[alt.Tooltip("player:N", title="Jogador"), alt.Tooltip("team:N", title="Time"), f"{metric}:Q"],
        )
        .properties(height=max(120, 28 * len(data)))
    )


def compare_chart(metricas: dict[str, dict[str, Any]], name_a: str, name_b: str) -> alt.Chart:
    """Barras agrupadas a partir de `compare_players(...)["metricas"]`."""
    rows = [
        {"metrica": label(m), "jogador": name, "valor": metricas[m][side]}
        for m in COMPARE_METRICS
        for name, side in ((name_a, "a"), (name_b, "b"))
    ]
    order = [label(m) for m in COMPARE_METRICS]
    return (
        alt.Chart(pd.DataFrame(rows))
        .mark_bar()
        .encode(
            x=alt.X("valor:Q", title="Valor"),
            y=alt.Y("metrica:N", sort=order, title=None),
            yOffset=alt.YOffset("jogador:N", sort=[name_a, name_b]),
            color=alt.Color("jogador:N", title="Jogador", sort=[name_a, name_b]),
            tooltip=["jogador:N", "metrica:N", "valor:Q"],
        )
        .properties(height=36 * len(COMPARE_METRICS))
    )


def stats_table(df_stats: pd.DataFrame) -> None:
    table = df_stats.rename(columns={"player": "Jogador", "team": "Time", **METRIC_LABELS})
    st.dataframe(table, hide_index=True, width="stretch")
