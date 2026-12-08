"""Acesso aos dados abertos do StatsBomb (via statsbombpy), com cache em memória.

O StatsBomb entrega alguns nomes com o apóstrofo duplicado (ex.: N''Golo Kanté). A correção é feita aqui, uma vez
por partida, junto do cache, e não em cada saída.
"""

from __future__ import annotations

import json
import warnings
from dataclasses import asdict, dataclass
from functools import lru_cache
from typing import Any

import pandas as pd
import requests
from statsbombpy import sb
from statsbombpy.api_client import NoAuthWarning

from app.core import events as ev
from app.core.exceptions import ExternalServiceError, InvalidInputError, MatchNotFoundError

# Sem credenciais o statsbombpy avisa a cada chamada; o projeto usa só os dados abertos.
warnings.filterwarnings("ignore", category=NoAuthWarning)

EVENT_NAME_COLUMNS = ("player", "pass_recipient", "substitution_replacement")
LINEUP_NAME_COLUMNS = ("player_name", "player_nickname")


def _validate_match_id(match_id: int) -> int:
    try:
        match_id = int(match_id)
    except (TypeError, ValueError) as e:
        raise InvalidInputError(f"ID de partida inválido: {match_id!r}") from e
    if match_id <= 0:
        raise InvalidInputError(f"ID de partida deve ser positivo: {match_id}")
    return match_id


def _call(fn, *args, not_found: str, **kwargs):
    try:
        return fn(*args, **kwargs)
    except requests.HTTPError as e:
        raise MatchNotFoundError(not_found) from e
    except requests.RequestException as e:
        raise ExternalServiceError(f"Falha ao acessar o StatsBomb: {e}") from e


def _records(df: pd.DataFrame) -> list[dict[str, Any]]:
    return json.loads(df.to_json(orient="records", force_ascii=False))


def _clean_names(df: pd.DataFrame, columns: tuple[str, ...]) -> pd.DataFrame:
    df = df.copy(deep=False)
    for name in columns:
        if name in df.columns:
            df[name] = df[name].str.replace("''", "'", regex=False)
    return df


@lru_cache(maxsize=16)
def _load_events_cached(match_id: int) -> pd.DataFrame:
    df = _call(sb.events, match_id=match_id, not_found=f"Partida {match_id} não encontrada no StatsBomb.")
    if df is None or df.empty:
        raise MatchNotFoundError(f"Partida {match_id} sem eventos no StatsBomb.")
    sort_cols = ["index"] if "index" in df.columns else ["period", "minute", "second"]
    return _clean_names(df.sort_values(sort_cols, kind="stable").reset_index(drop=True), EVENT_NAME_COLUMNS)


@lru_cache(maxsize=16)
def _load_lineups_cached(match_id: int) -> dict[str, pd.DataFrame]:
    lineups = _call(sb.lineups, match_id=match_id, not_found=f"Escalações da partida {match_id} não encontradas.")
    if not lineups:
        raise MatchNotFoundError(f"Partida {match_id} sem escalações no StatsBomb.")
    return {team: _clean_names(df, LINEUP_NAME_COLUMNS) for team, df in lineups.items()}


def load_events(match_id: int) -> pd.DataFrame:
    return _load_events_cached(_validate_match_id(match_id)).copy(deep=False)


def load_lineups(match_id: int) -> dict[str, pd.DataFrame]:
    return {team: df.copy(deep=False) for team, df in _load_lineups_cached(_validate_match_id(match_id)).items()}


def get_match_raw(match_id: int, limit: int | None = None) -> dict[str, Any]:
    """Item 1: dados brutos da partida. `limit` corta os eventos antes da serialização."""
    match_id = _validate_match_id(match_id)
    events = load_events(match_id)
    return {
        "match_id": match_id,
        "total_events": len(events),
        "events": _records(events if limit is None else events.head(limit)),
        "lineups": {team: _records(df) for team, df in load_lineups(match_id).items()},
    }


@lru_cache(maxsize=1)
def _competitions_cached() -> tuple[dict[str, Any], ...]:
    df = _call(sb.competitions, not_found="Lista de competições indisponível.")
    cols = ["competition_id", "season_id", "competition_name", "season_name", "country_name", "competition_gender"]
    df = df[[c for c in cols if c in df.columns]].sort_values(["competition_name", "season_name"])
    return tuple(_records(df))


def list_competitions() -> list[dict[str, Any]]:
    return [dict(r) for r in _competitions_cached()]


@lru_cache(maxsize=64)
def _matches_cached(competition_id: int, season_id: int) -> pd.DataFrame:
    df = _call(
        sb.matches,
        competition_id=competition_id,
        season_id=season_id,
        not_found=f"Competição {competition_id}/temporada {season_id} não encontrada.",
    )
    if df is None or df.empty:
        raise MatchNotFoundError(f"Nenhuma partida para competição {competition_id}/temporada {season_id}.")
    return df


_MATCH_COLS = [
    "match_id",
    "match_date",
    "home_team",
    "away_team",
    "home_score",
    "away_score",
    "competition_stage",
    "stadium",
    "referee",
]


def list_matches(competition_id: int, season_id: int) -> list[dict[str, Any]]:
    df = _matches_cached(int(competition_id), int(season_id))
    df = df[[c for c in _MATCH_COLS if c in df.columns]].sort_values(["match_date", "match_id"])
    return _records(df)


@dataclass
class MatchInfo:
    match_id: int
    home_team: str
    away_team: str
    home_score: int
    away_score: int
    shootout: dict[str, int] | None = None
    match_date: str | None = None
    competition: str | None = None
    season: str | None = None
    competition_stage: str | None = None
    stadium: str | None = None
    referee: str | None = None

    @property
    def scoreline(self) -> str:
        text = f"{self.home_team} {self.home_score} x {self.away_score} {self.away_team}"
        if self.shootout:
            text += f" (pênaltis: {self.shootout.get(self.home_team, 0)} x {self.shootout.get(self.away_team, 0)})"
        return text

    def to_dict(self) -> dict[str, Any]:
        return asdict(self) | {"scoreline": self.scoreline}


def _clean(value: Any) -> Any:
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    return str(value)


def get_match_info(match_id: int, competition_id: int | None = None, season_id: int | None = None) -> MatchInfo:
    match_id = _validate_match_id(match_id)
    df = load_events(match_id)
    score = ev.compute_score(df)
    shootout = ev.compute_shootout(df)
    home, away = ev.teams(df)

    meta: dict[str, Any] = {}
    if competition_id is not None and season_id is not None:
        matches = _matches_cached(int(competition_id), int(season_id))
        row = matches[matches["match_id"] == match_id]
        if not row.empty:
            r = row.iloc[0]
            meta_home, meta_away = str(r["home_team"]), str(r["away_team"])
            # Só usa os nomes de sb.matches se baterem com os dos eventos; senão o placar sairia 0 x 0.
            if {meta_home, meta_away} <= score.keys():
                home, away = meta_home, meta_away
            meta = {
                "match_date": _clean(r.get("match_date")),
                "competition": _clean(r.get("competition")),
                "season": _clean(r.get("season")),
                "competition_stage": _clean(r.get("competition_stage")),
                "stadium": _clean(r.get("stadium")),
                "referee": _clean(r.get("referee")),
            }

    return MatchInfo(
        match_id=match_id,
        home_team=home,
        away_team=away,
        home_score=score.get(home, 0),
        away_score=score.get(away, 0),
        shootout=shootout,
        **meta,
    )
