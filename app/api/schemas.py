"""Modelos Pydantic de entrada e saída da API."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.core.players import PlayerStats
from app.core.prompts import NarrationStyleName


class ErrorResponse(BaseModel):
    detail: str
    suggestions: list[str] = []


class MatchRef(BaseModel):
    match_id: int = Field(gt=0, description="ID da partida no StatsBomb (ex.: 8658, final da Copa de 2018)")
    competition_id: int | None = Field(default=None, gt=0, description="Opcional: enriquece os metadados")
    season_id: int | None = Field(default=None, gt=0, description="Opcional: enriquece os metadados")


class KeyEventOut(BaseModel):
    minute: int
    second: int
    period: int
    team: str
    player: str | None
    kind: str
    label: str
    detail: str = ""


class MatchSummaryRequest(MatchRef):
    pass


class MatchSummaryResponse(BaseModel):
    match_id: int
    home_team: str
    away_team: str
    score: dict[str, int]
    scoreline: str
    shootout: dict[str, int] | None = None
    key_events: list[KeyEventOut]
    summary: str


class PlayerProfileRequest(BaseModel):
    match_id: int = Field(gt=0)
    player_name: str = Field(min_length=2, description="Nome, apelido ou sobrenome (ex.: 'Mbappé', 'Modrić')")


class PlayerProfileResponse(BaseModel):
    match_id: int
    player_name: str
    nickname: str | None
    team: str
    jersey_number: int | None
    positions: list[str]
    minutes_played: int
    stats: PlayerStats


class NarrationRequest(MatchRef):
    style: NarrationStyleName = Field(description="formal, humoristico ou tecnico")


class NarrationResponse(BaseModel):
    match_id: int
    style: NarrationStyleName
    scoreline: str
    narration: str


class PlayerOut(BaseModel):
    name: str
    nickname: str | None
    display_name: str
    team: str
    jersey_number: int | None
    played: bool
