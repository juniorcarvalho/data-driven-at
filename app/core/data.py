"""Eventos e escalações da partida já limpos, para o resto do core e para a UI.

O StatsBomb entrega alguns nomes com o apóstrofo duplicado (ex.: N''Golo Kanté). A correção é feita aqui, uma vez
por partida, e não em cada saída.
"""

from __future__ import annotations

from functools import lru_cache

import pandas as pd

from app.core import statsbomb_client as client

EVENT_NAME_COLUMNS = ("player", "pass_recipient", "substitution_replacement")
LINEUP_NAME_COLUMNS = ("player_name", "player_nickname")


def _clean_names(df: pd.DataFrame, columns: tuple[str, ...]) -> pd.DataFrame:
    df = df.copy(deep=False)
    for name in columns:
        if name in df.columns:
            df[name] = df[name].str.replace("''", "'", regex=False)
    return df


@lru_cache(maxsize=32)
def _events(match_id: int) -> pd.DataFrame:
    return _clean_names(client.load_events(match_id), EVENT_NAME_COLUMNS)


@lru_cache(maxsize=32)
def _lineups(match_id: int) -> dict[str, pd.DataFrame]:
    return {team: _clean_names(df, LINEUP_NAME_COLUMNS) for team, df in client.load_lineups(match_id).items()}


def load_events(match_id: int) -> pd.DataFrame:
    return _events(match_id).copy(deep=False)


def load_lineups(match_id: int) -> dict[str, pd.DataFrame]:
    return {team: df.copy(deep=False) for team, df in _lineups(match_id).items()}
