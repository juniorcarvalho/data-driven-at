"""Acesso aos dados abertos do StatsBomb (via statsbombpy), com cache em memória."""
from __future__ import annotations

import json
import warnings
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from typing import Any

import pandas as pd
import requests
from statsbombpy import sb
from statsbombpy.api_client import NoAuthWarning

from app.core import events as ev
from app.core.exceptions import ExternalServiceError, InvalidInputError, MatchNotFoundError

# Sem credenciais o statsbombpy usa os dados abertos e avisa a cada chamada.
warnings.filterwarnings("ignore", category=NoAuthWarning)


def _validate_match_id(match_id: int) -> int:
    try:
        match_id = int(match_id)
    except (TypeError, ValueError) as e:
        raise InvalidInputError(f"ID de partida inválido: {match_id!r}") from e
    if match_id <= 0:
        raise InvalidInputError(f"ID de partida deve ser positivo: {match_id}")
    return match_id


def _call(fn, *args, not_found: str, **kwargs):
    """Chama o statsbombpy traduzindo erros de HTTP/rede para exceções de domínio."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", NoAuthWarning)
            return fn(*args, **kwargs)
    except requests.HTTPError as e:
        raise MatchNotFoundError(not_found) from e
    except requests.RequestException as e:
        raise ExternalServiceError(f"Falha ao acessar o StatsBomb: {e}") from e


def _records(df: pd.DataFrame) -> list[dict[str, Any]]:
    """DataFrame → lista de dicts serializável em JSON (NaN → None, tipos numpy → nativos)."""
    return json.loads(df.to_json(orient="records", force_ascii=False))


# --------------------------------------------------------------------------- eventos/lineups


@lru_cache(maxsize=32)
def _load_events_cached(match_id: int) -> pd.DataFrame:
    df = _call(sb.events, match_id=match_id, not_found=f"Partida {match_id} não encontrada no StatsBomb.")
    if df is None or df.empty:
        raise MatchNotFoundError(f"Partida {match_id} sem eventos no StatsBomb.")
    # O statsbombpy agrupa por tipo; a ordem cronológica é a coluna `index`.
    sort_cols = [c for c in ("index",) if c in df.columns] or ["period", "minute", "second"]
    return df.sort_values(sort_cols, kind="stable").reset_index(drop=True)


@lru_cache(maxsize=32)
def _load_lineups_cached(match_id: int) -> dict[str, pd.DataFrame]:
    lineups = _call(sb.lineups, match_id=match_id, not_found=f"Escalações da partida {match_id} não encontradas.")
    if not lineups:
        raise MatchNotFoundError(f"Partida {match_id} sem escalações no StatsBomb.")
    return lineups


def load_events(match_id: int) -> pd.DataFrame:
    """Eventos da partida (uma linha por evento), em ordem cronológica. Devolve uma cópia do cache."""
    return _load_events_cached(_validate_match_id(match_id)).copy()


def load_lineups(match_id: int) -> dict[str, pd.DataFrame]:
    """Escalações `{time: DataFrame}` (player_name, player_nickname, jersey_number, cards, positions)."""
    return {team: df.copy() for team, df in _load_lineups_cached(_validate_match_id(match_id)).items()}


def get_match_raw(match_id: int) -> dict[str, Any]:
    """Item 1 do AT: recebe o ID da partida e retorna os dados brutos (eventos e escalações) em JSON."""
    match_id = _validate_match_id(match_id)
    return {
        "match_id": match_id,
        "events": _records(load_events(match_id)),
        "lineups": {team: _records(df) for team, df in load_lineups(match_id).items()},
    }


# --------------------------------------------------------------------------- competições/partidas


@lru_cache(maxsize=1)
def _competitions_cached() -> tuple[dict[str, Any], ...]:
    df = _call(sb.competitions, not_found="Lista de competições indisponível.")
    cols = ["competition_id", "season_id", "competition_name", "season_name", "country_name", "competition_gender"]
    df = df[[c for c in cols if c in df.columns]].sort_values(["competition_name", "season_name"])
    return tuple(_records(df))


def list_competitions() -> list[dict[str, Any]]:
    """Competições/temporadas disponíveis nos dados abertos."""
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
    "match_id", "match_date", "home_team", "away_team", "home_score", "away_score",
    "competition_stage", "stadium", "referee",
]


def list_matches(competition_id: int, season_id: int) -> list[dict[str, Any]]:
    """Partidas de uma competição/temporada, por data."""
    df = _matches_cached(int(competition_id), int(season_id))
    df = df[[c for c in _MATCH_COLS if c in df.columns]].sort_values(["match_date", "match_id"])
    return _records(df)


# --------------------------------------------------------------------------- metadados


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
    score: dict[str, int] = field(default_factory=dict)

    @property
    def scoreline(self) -> str:
        text = f"{self.home_team} {self.home_score} x {self.away_score} {self.away_team}"
        if self.shootout:
            text += (
                f" (pênaltis: {self.shootout.get(self.home_team, 0)} x "
                f"{self.shootout.get(self.away_team, 0)})"
            )
        return text

    def to_dict(self) -> dict[str, Any]:
        return asdict(self) | {"scoreline": self.scoreline}


def _clean(value: Any) -> Any:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    return str(value)


def get_match_info(
    match_id: int, competition_id: int | None = None, season_id: int | None = None
) -> MatchInfo:
    """Metadados da partida. Com competição/temporada, usa `sb.matches`; senão, deriva dos eventos.

    O placar sempre vem de `events.compute_score` (consistente com os eventos analisados).
    """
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
            home, away = str(r["home_team"]), str(r["away_team"])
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
        score=score,
        **meta,
    )
