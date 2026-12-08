"""Endpoints da API."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query

from app.api.llm import LLMClient, get_llm, narrate_match, summarize_match
from app.api.schemas import (
    ErrorResponse,
    KeyEventOut,
    MatchSummaryRequest,
    MatchSummaryResponse,
    NarrationRequest,
    NarrationResponse,
    PlayerOut,
    PlayerProfileRequest,
    PlayerProfileResponse,
)
from app.core import players as pl
from app.core import statsbomb_client as client

router = APIRouter()

ERRORS: dict[int | str, dict[str, Any]] = {
    404: {"model": ErrorResponse, "description": "Partida ou jogador não encontrado"},
    422: {"model": ErrorResponse, "description": "Entrada inválida (validação ou valor fora do domínio)"},
    503: {"model": ErrorResponse, "description": "LLM ou StatsBomb indisponível / chave ausente"},
}

MatchIdPath = Annotated[int, Path(gt=0, description="ID da partida no StatsBomb")]
LLM = Annotated[LLMClient, Depends(get_llm)]


@router.get("/health", tags=["apoio"])
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/competitions", tags=["apoio"])
def competitions() -> list[dict[str, Any]]:
    return client.list_competitions()


@router.get("/matches", tags=["apoio"], responses=ERRORS)
def matches(
    competition_id: Annotated[int, Query(gt=0, description="ex.: 43 (Copa do Mundo)")],
    season_id: Annotated[int, Query(gt=0, description="ex.: 3 (2018)")],
) -> list[dict[str, Any]]:
    return client.list_matches(competition_id, season_id)


@router.get("/matches/{match_id}/raw", tags=["apoio"], responses=ERRORS)
def match_raw(
    match_id: MatchIdPath,
    limit: Annotated[int | None, Query(gt=0, description="Limita o número de eventos devolvidos")] = None,
) -> dict[str, Any]:
    """Item 1: dados brutos da partida (eventos e escalações)."""
    return client.get_match_raw(match_id, limit)


@router.get("/matches/{match_id}/players", tags=["apoio"], responses=ERRORS)
def match_players(match_id: MatchIdPath) -> list[PlayerOut]:
    return [PlayerOut(**p.to_dict()) for p in pl.match_players(match_id)]


def _summary(req: MatchSummaryRequest, llm: LLMClient) -> MatchSummaryResponse:
    info, key_events, summary = summarize_match(req.match_id, llm, req.competition_id, req.season_id)
    return MatchSummaryResponse(
        match_id=info.match_id,
        home_team=info.home_team,
        away_team=info.away_team,
        score={info.home_team: info.home_score, info.away_team: info.away_score},
        scoreline=info.scoreline,
        shootout=info.shootout,
        key_events=[KeyEventOut(**e.to_dict()) for e in key_events],
        summary=summary,
    )


@router.post("/match_summary", tags=["funcionalidades"], responses=ERRORS)
def match_summary(req: MatchSummaryRequest, llm: LLM) -> MatchSummaryResponse:
    """Sumarização da partida: placar, eventos principais e resumo em texto gerado pelo LLM."""
    return _summary(req, llm)


@router.get("/match_summary", tags=["funcionalidades"], responses=ERRORS)
def match_summary_get(req: Annotated[MatchSummaryRequest, Query()], llm: LLM) -> MatchSummaryResponse:
    """Mesmo que o POST, com query params (útil no navegador)."""
    return _summary(req, llm)


@router.post("/player_profile", tags=["funcionalidades"], responses=ERRORS)
def player_profile_route(req: PlayerProfileRequest) -> PlayerProfileResponse:
    """Perfil do jogador na partida (determinístico, sem LLM)."""
    return PlayerProfileResponse(**pl.player_profile(req.match_id, req.player_name).to_dict())


@router.post("/match_narrative", tags=["funcionalidades"], responses=ERRORS)
def match_narrative(req: NarrationRequest, llm: LLM) -> NarrationResponse:
    """Narração personalizada nos estilos formal, humorístico ou técnico."""
    info, narration = narrate_match(req.match_id, req.style, llm, req.competition_id, req.season_id)
    return NarrationResponse(match_id=info.match_id, style=req.style, scoreline=info.scoreline, narration=narration)
