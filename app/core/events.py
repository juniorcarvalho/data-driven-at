"""Funções puras sobre o DataFrame de eventos do StatsBomb: placar, eventos principais, timeline e filtros."""

from __future__ import annotations

import unicodedata
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from typing import Any, Literal

import numpy as np
import pandas as pd

from app.core.exceptions import InvalidInputError

REGULAR_PERIODS = 4  # 1º/2º tempo + prorrogação; o período 5 é a disputa de pênaltis
SHOOTOUT_PERIOD = 5
ON_TARGET = {"Goal", "Saved", "Saved To Post"}

KIND_LABELS = {
    "goal": "Gol",
    "own_goal": "Gol contra",
    "assist": "Assistência",
    "yellow_card": "Cartão amarelo",
    "second_yellow": "Segundo amarelo (expulsão)",
    "red_card": "Cartão vermelho",
    "substitution": "Substituição",
    "shot": "Finalização",
    "shot_assist": "Passe para finalização",
    "foul": "Falta",
}

PERIOD_LABELS = {1: "1T", 2: "2T", 3: "1T prorr.", 4: "2T prorr.", 5: "pênaltis"}

_CARD_KINDS = {"Yellow Card": "yellow_card", "Second Yellow": "second_yellow", "Red Card": "red_card"}

EVENT_CATEGORIES = ("gols", "cartões", "finalizações", "passes", "faltas", "substituições", "todos")


def normalize(text: Any) -> str:
    if text is None or (isinstance(text, float) and np.isnan(text)):
        return ""
    nfkd = unicodedata.normalize("NFKD", str(text))
    return " ".join("".join(c for c in nfkd if not unicodedata.combining(c)).lower().split())


def col(df: pd.DataFrame, name: str) -> pd.Series:
    if name in df.columns:
        return df[name]
    return pd.Series(np.nan, index=df.index, dtype=object)


def is_true(series: pd.Series) -> pd.Series:
    return series.eq(True)


def contains(series: pd.Series, query: str) -> pd.Series:
    q = normalize(query)
    hits = [v for v in series.dropna().unique() if q in normalize(v)]
    return series.isin(hits)


def regular_time(df: pd.DataFrame) -> pd.DataFrame:
    return df[col(df, "period") <= REGULAR_PERIODS]


def scope_periods(df: pd.DataFrame, period: int | None = None) -> pd.DataFrame:
    if period is None:
        return regular_time(df)
    p = _int(period, -1)
    if p not in PERIOD_LABELS:
        raise InvalidInputError(f"Período inválido: {period!r}. Use 1 a 5.")
    return df[col(df, "period") == p]


def card_mask(df: pd.DataFrame) -> pd.Series:
    return col(df, "foul_committed_card").notna() | col(df, "bad_behaviour_card").notna()


def _is_type(df: pd.DataFrame, type_name: str) -> pd.Series:
    return col(df, "type") == type_name


def _goal_shots(df: pd.DataFrame) -> pd.Series:
    return _is_type(df, "Shot") & (col(df, "shot_outcome") == "Goal")


def _card_value(row: pd.Series) -> tuple[str | None, str]:
    for name, origin in (("foul_committed_card", "falta"), ("bad_behaviour_card", "comportamento")):
        v = opt_str(row.get(name))
        if v:
            return v, origin
    return None, ""


def teams(df: pd.DataFrame) -> tuple[str, str]:
    xi = df[_is_type(df, "Starting XI")]
    names = list(dict.fromkeys(xi["team"].dropna().astype(str))) if not xi.empty else []
    if len(names) < 2:
        names = list(dict.fromkeys(names + list(col(df, "team").dropna().astype(str))))
    if len(names) < 2:
        raise InvalidInputError("Não foi possível identificar os dois times da partida.")
    return names[0], names[1]


def opponent(df: pd.DataFrame, team: str) -> str:
    home, away = teams(df)
    return away if team == home else home


def _int(v: Any, default: int = 0) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def opt_str(v: Any) -> str | None:
    return v if isinstance(v, str) and v else None


def _tally(df: pd.DataFrame, mask: pd.Series) -> dict[str, int]:
    home, away = teams(df)
    counts = df.loc[mask, "team"].value_counts()
    return {home: 0, away: 0} | {str(t): int(n) for t, n in counts.items()}


def compute_score(df: pd.DataFrame) -> dict[str, int]:
    regular = col(df, "period") <= REGULAR_PERIODS
    return _tally(df, (_goal_shots(df) | _is_type(df, "Own Goal For")) & regular)


def compute_shootout(df: pd.DataFrame) -> dict[str, int] | None:
    in_shootout = col(df, "period") == SHOOTOUT_PERIOD
    if not in_shootout.any():
        return None
    return _tally(df, _goal_shots(df) & in_shootout)


@dataclass
class KeyEvent:
    minute: int
    second: int
    period: int
    team: str
    player: str | None
    kind: str
    detail: str = ""

    @property
    def label(self) -> str:
        return KIND_LABELS.get(self.kind, self.kind)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self) | {"label": self.label}

    def to_line(self) -> str:
        period = PERIOD_LABELS.get(self.period, f"P{self.period}")
        who = f": {self.player}" if self.player else ""
        extra = f" ({self.detail})" if self.detail else ""
        return f"{self.minute}' [{period}] {self.team} — {self.label}{who}{extra}"


def _event(row: pd.Series, kind: str, detail: str = "", team: str | None = None) -> KeyEvent:
    return KeyEvent(
        minute=_int(row.get("minute")),
        second=_int(row.get("second")),
        period=_int(row.get("period")),
        team=team or str(row.get("team")),
        player=opt_str(row.get("player")),
        kind=kind,
        detail=detail,
    )


def _sort_key(e: KeyEvent) -> tuple[int, int, int]:
    return (e.period, e.minute, e.second)


def extract_key_events(df: pd.DataFrame) -> list[KeyEvent]:
    df = regular_time(df)
    out: list[KeyEvent] = []

    shots = df[_goal_shots(df)]
    scorer_by_key_pass = {
        kp: scorer for kp, scorer in zip(col(shots, "shot_key_pass_id"), col(shots, "player")) if isinstance(kp, str)
    }
    for _, row in shots.iterrows():
        out.append(_event(row, "goal", "pênalti" if row.get("shot_type") == "Penalty" else ""))

    own_goals = df[_is_type(df, "Own Goal Against")]
    if not own_goals.empty:
        home, away = teams(df)
        for _, row in own_goals.iterrows():
            team = str(row.get("team"))
            beneficiary = away if team == home else home
            detail = f"jogador do {team} marcou contra; o gol conta para o {beneficiary}"
            out.append(_event(row, "own_goal", detail, team=beneficiary))

    assists = df[_is_type(df, "Pass") & is_true(col(df, "pass_goal_assist"))]
    for _, row in assists.iterrows():
        scorer = scorer_by_key_pass.get(row.get("id")) or opt_str(row.get("pass_recipient"))
        out.append(_event(row, "assist", f"para o gol de {scorer}" if scorer else ""))

    for _, row in df[card_mask(df)].iterrows():
        card, origin = _card_value(row)
        if card in _CARD_KINDS:
            out.append(_event(row, _CARD_KINDS[card], origin))

    for _, row in df[_is_type(df, "Substitution")].iterrows():
        replacement = opt_str(row.get("substitution_replacement"))
        out.append(_event(row, "substitution", f"entra {replacement}"))

    return sorted(out, key=_sort_key)


def build_timeline(df: pd.DataFrame, detail: Literal["basic", "full"] = "basic") -> list[str]:
    if detail not in ("basic", "full"):
        raise InvalidInputError(f"detail deve ser 'basic' ou 'full', não {detail!r}")
    items = extract_key_events(df)
    if detail == "full":
        regular = regular_time(df)
        for _, row in regular[_is_type(regular, "Shot")].iterrows():
            xg = row.get("shot_statsbomb_xg")
            parts = [str(row.get("shot_outcome"))]
            if row.get("shot_type") == "Penalty":
                parts.append("pênalti")
            if isinstance(xg, (int, float)) and not np.isnan(xg):
                parts.append(f"xG {xg:.2f}")
            items.append(_event(row, "shot", ", ".join(parts)))
        for _, row in regular[_is_type(regular, "Pass") & is_true(col(regular, "pass_shot_assist"))].iterrows():
            recipient = opt_str(row.get("pass_recipient"))
            items.append(_event(row, "shot_assist", f"para {recipient}" if recipient else ""))
        for _, row in regular[_is_type(regular, "Foul Committed")].iterrows():
            items.append(_event(row, "foul", "cometida"))
        items.sort(key=_sort_key)
    return [e.to_line() for e in items]


def _category_mask(df: pd.DataFrame, category: str) -> pd.Series:
    cat = normalize(category)
    if cat == "gols":
        return (_goal_shots(df) & (col(df, "period") <= REGULAR_PERIODS)) | _is_type(df, "Own Goal Against")
    if cat == "cartoes":
        return card_mask(df)
    if cat == "finalizacoes":
        return _is_type(df, "Shot")
    if cat == "passes":
        return _is_type(df, "Pass")
    if cat == "faltas":
        return _is_type(df, "Foul Committed")
    if cat == "substituicoes":
        return _is_type(df, "Substitution")
    if cat == "todos":
        return pd.Series(True, index=df.index)
    raise InvalidInputError(
        f"Categoria de evento desconhecida: {category!r}. Use uma de: {', '.join(EVENT_CATEGORIES)}."
    )


def _credited_team(df: pd.DataFrame) -> pd.Series:
    """Time de cada evento, mas com o gol contra (`Own Goal Against`) creditado ao adversário beneficiado."""
    team = col(df, "team")
    own_goal = _is_type(df, "Own Goal Against")
    if not own_goal.any():
        return team
    home, away = teams(df)
    return team.where(~own_goal, team.map({home: away, away: home}))


def filter_events(
    df: pd.DataFrame,
    types: str | Iterable[str] | None = None,
    team: str | None = None,
    player: str | None = None,
    period: int | None = None,
) -> pd.DataFrame:
    """Filtra eventos. `player` é o nome exato (resolva antes com `resolve_player`); `team` aceita parte do nome.

    Sem `period`, usa só o tempo regular (como o ranking); a disputa de pênaltis é `period=5`.
    """
    mask = pd.Series(True, index=df.index)
    if types:
        if isinstance(types, str):
            types = [types]
        type_mask = pd.Series(False, index=df.index)
        for t in types:
            type_mask |= _category_mask(df, t)
        mask &= type_mask
    if team:
        mask &= contains(_credited_team(df), team)
    if player:
        mask &= col(df, "player") == player
    return scope_periods(df[mask.astype(bool)], period)
