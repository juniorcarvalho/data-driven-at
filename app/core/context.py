"""Contexto da partida para os prompts do LLM (compartilhado pela API e pela UI)."""

from __future__ import annotations

from typing import Literal

from app.core import data
from app.core import events as ev
from app.core import statsbomb_client as client
from app.core.events import KeyEvent
from app.core.prompts import format_match_context
from app.core.statsbomb_client import MatchInfo


def build_match_context(
    match_id: int,
    detail: Literal["basic", "full"] = "basic",
    competition_id: int | None = None,
    season_id: int | None = None,
) -> tuple[MatchInfo, list[KeyEvent], str]:
    """Carrega a partida e devolve (info, eventos principais, texto de contexto para o prompt)."""
    info = client.get_match_info(match_id, competition_id, season_id)
    df = data.load_events(match_id)
    key_events = ev.extract_key_events(df)
    timeline = ev.build_timeline(df, "full") if detail == "full" else None
    return info, key_events, format_match_context(info, key_events, timeline)
