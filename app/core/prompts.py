"""Textos de prompt compartilhados pelas duas versões (FastAPI e Streamlit)."""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING, Literal

from app.core.exceptions import InvalidInputError

if TYPE_CHECKING:
    from app.core.events import KeyEvent
    from app.core.statsbomb_client import MatchInfo

NarrationStyleName = Literal["formal", "humoristico", "tecnico"]

TEAM_NAMES_RULE = (
    "Os times vêm em inglês nos dados (ex.: France, Croatia): no texto, escreva o nome em português "
    "(França, Croácia), com o artigo correto (a França, a Croácia)."
)

_FACT_RULES = (
    "Regras obrigatórias:\n"
    "- Escreva em português do Brasil.\n"
    "- Use SOMENTE os fatos fornecidos no contexto. Nunca invente jogadores, minutos, gols, cartões ou números.\n"
    "- Se uma informação não estiver no contexto, não a mencione.\n"
    "- Cite os jogadores pelos nomes como aparecem no contexto.\n"
    f"- {TEAM_NAMES_RULE}"
)

SUMMARY_PROMPT = (
    "Você é um analista de futebol que escreve resumos curtos de partidas.\n\n"
    f"{_FACT_RULES}\n\n"
    "Formato:\n"
    "- Comece pelo placar final (quem venceu, ou se empatou, e por quanto).\n"
    "- Cite TODOS os gols dos eventos principais (autor e minuto), inclusive gols contra, sem omitir nenhum: "
    "o número de gols citados deve ser igual ao total de gols informado no contexto.\n"
    "- Cite também as assistências e os cartões.\n"
    "- Um ou dois parágrafos, no máximo 150 palavras.\n\n"
    'Exemplo de estilo: "O Brasil venceu a Argentina por 3 a 1. Os destaques foram os gols de João e Lucas, '
    'além de uma assistência de Ana."'
)

NARRATION_PROMPTS: dict[str, str] = {
    "formal": (
        "Você é um narrador esportivo em estilo FORMAL: técnico e objetivo.\n\n"
        f"{_FACT_RULES}\n\n"
        "Narre a partida em ordem cronológica, com linguagem sóbria e precisa, sem gírias nem exageros. "
        "Destaque placar, todos os gols, assistências, cartões e substituições. Até 4 parágrafos."
    ),
    "humoristico": (
        "Você é um narrador esportivo em estilo HUMORÍSTICO: descontraído e criativo.\n\n"
        f"{_FACT_RULES}\n"
        "- O humor está no tom (trocadilhos, comparações, exageros bem-humorados), nunca nos fatos: "
        "placar, autores e minutos devem ser exatamente os do contexto.\n"
        "- Sem ofensas a jogadores, times ou países.\n\n"
        "Narre a partida em ordem cronológica, com energia e criatividade. Até 4 parágrafos."
    ),
    "tecnico": (
        "Você é um analista de desempenho que narra a partida em estilo TÉCNICO: análise detalhada dos eventos.\n\n"
        f"{_FACT_RULES}\n\n"
        "Use a linha do tempo detalhada (finalizações com resultado e xG, passes para finalização, faltas) para "
        "analisar o volume e a qualidade das chances de cada time, a eficiência (gols × xG), os momentos de "
        "virada e o impacto de cartões e substituições. Organize em seções curtas (Placar e contexto, Ataque, "
        "Momentos-chave, Conclusão)."
    ),
}

NARRATION_STYLES: tuple[str, ...] = tuple(NARRATION_PROMPTS)

# A narração técnica recebe a timeline completa; as demais, só os eventos principais.
NARRATION_TIMELINE_DETAIL: dict[str, Literal["basic", "full"]] = {
    "formal": "basic",
    "humoristico": "basic",
    "tecnico": "full",
}


def get_narration_prompt(style: str) -> str:
    return narration_spec(style)[0]


def narration_spec(style: str) -> tuple[str, Literal["basic", "full"]]:
    """(prompt de sistema, detalhe da timeline) do estilo; lança InvalidInputError se o estilo não existir."""
    if style not in NARRATION_PROMPTS:
        raise InvalidInputError(f"Estilo de narração desconhecido: {style!r}. Use: {', '.join(NARRATION_STYLES)}.")
    return NARRATION_PROMPTS[style], NARRATION_TIMELINE_DETAIL[style]


def format_match_context(
    info: MatchInfo,
    key_events: Iterable[KeyEvent],
    timeline: Iterable[str] | None = None,
) -> str:
    lines = [f"Partida {info.match_id}: {info.home_team} x {info.away_team}"]
    meta = [
        ("Competição", " ".join(x for x in (info.competition, info.season) if x)),
        ("Fase", info.competition_stage),
        ("Data", info.match_date),
        ("Estádio", info.stadium),
        ("Árbitro", info.referee),
    ]
    lines += [f"{label}: {value}" for label, value in meta if value]
    lines.append(f"Placar final: {info.home_team} {info.home_score} x {info.away_score} {info.away_team}")
    lines.append(f"Total de gols (sem a disputa de pênaltis): {info.home_score + info.away_score}")
    if info.shootout:
        lines.append(
            f"Disputa de pênaltis: {info.home_team} {info.shootout.get(info.home_team, 0)} x "
            f"{info.shootout.get(info.away_team, 0)} {info.away_team}"
        )

    lines.append("\nEventos principais:")
    lines += [f"- {e.to_line()}" for e in key_events] or ["- (nenhum)"]

    if timeline:
        lines.append("\nLinha do tempo detalhada:")
        lines += [f"- {t}" for t in timeline]
    return "\n".join(lines)
