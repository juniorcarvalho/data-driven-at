"""Funções puras sobre o DataFrame de eventos do StatsBomb: placar, eventos principais, timeline e filtros."""
from __future__ import annotations

import unicodedata
from dataclasses import asdict, dataclass
from typing import Any, Iterable, Literal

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


# --------------------------------------------------------------------------- helpers


def normalize(text: Any) -> str:
    """Remove acentos, caixa baixa e espaços extras (para comparar nomes)."""
    if text is None or (isinstance(text, float) and np.isnan(text)):
        return ""
    nfkd = unicodedata.normalize("NFKD", str(text))
    return " ".join("".join(c for c in nfkd if not unicodedata.combining(c)).lower().split())


def col(df: pd.DataFrame, name: str) -> pd.Series:
    """Coluna opcional: se não existir na partida, devolve uma série de NaN com o mesmo índice."""
    if name in df.columns:
        return df[name]
    return pd.Series(np.nan, index=df.index, dtype=object)


def is_true(series: pd.Series) -> pd.Series:
    """Booleanos do StatsBomb vêm como True/NaN."""
    return series.map(lambda v: v is True or v == True)  # noqa: E712 (aceita np.bool_)


def _is_type(df: pd.DataFrame, type_name: str) -> pd.Series:
    return col(df, "type") == type_name


def _goal_shots(df: pd.DataFrame) -> pd.Series:
    return _is_type(df, "Shot") & (col(df, "shot_outcome") == "Goal")


def _card_value(row: pd.Series) -> str | None:
    for name in ("foul_committed_card", "bad_behaviour_card"):
        v = row.get(name)
        if isinstance(v, str) and v:
            return v
    return None


def teams(df: pd.DataFrame) -> tuple[str, str]:
    """(mandante, visitante): pelos dois `Starting XI` (o primeiro é o mandante); senão, pela ordem dos eventos."""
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


def _str(v: Any) -> str | None:
    return v if isinstance(v, str) and v else None


# --------------------------------------------------------------------------- placar


def compute_score(df: pd.DataFrame) -> dict[str, int]:
    """Gols por time (períodos 1–4): chutes convertidos + `Own Goal For`. Não inclui a disputa de pênaltis."""
    home, away = teams(df)
    score = {home: 0, away: 0}
    regular = col(df, "period") <= REGULAR_PERIODS
    for team in df.loc[_goal_shots(df) & regular, "team"]:
        score[team] = score.get(team, 0) + 1
    for team in df.loc[_is_type(df, "Own Goal For") & regular, "team"]:
        score[team] = score.get(team, 0) + 1
    return score


def compute_shootout(df: pd.DataFrame) -> dict[str, int] | None:
    """Placar da disputa de pênaltis (período 5), ou None se não houve."""
    shootout = df[col(df, "period") == SHOOTOUT_PERIOD]
    if shootout.empty:
        return None
    home, away = teams(df)
    result = {home: 0, away: 0}
    for team in shootout.loc[_goal_shots(shootout), "team"]:
        result[team] = result.get(team, 0) + 1
    return result


# --------------------------------------------------------------------------- eventos principais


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
        player=_str(row.get("player")),
        kind=kind,
        detail=detail,
    )


def _sort_key(e: KeyEvent) -> tuple[int, int, int]:
    return (e.period, e.minute, e.second)


def extract_key_events(df: pd.DataFrame) -> list[KeyEvent]:
    """Gols, gols contra, assistências, cartões e substituições, em ordem cronológica (sem a disputa de pênaltis)."""
    df = df[col(df, "period") <= REGULAR_PERIODS]
    out: list[KeyEvent] = []

    shots = df[_goal_shots(df)]
    scorer_by_key_pass = {
        kp: scorer for kp, scorer in zip(col(shots, "shot_key_pass_id"), col(shots, "player"))
        if isinstance(kp, str)
    }
    for _, row in shots.iterrows():
        out.append(_event(row, "goal", "pênalti" if row.get("shot_type") == "Penalty" else ""))

    for _, row in df[_is_type(df, "Own Goal Against")].iterrows():
        out.append(_event(row, "own_goal", f"jogador do {row.get('team')}", team=opponent(df, str(row.get("team")))))

    assists = df[_is_type(df, "Pass") & is_true(col(df, "pass_goal_assist"))]
    for _, row in assists.iterrows():
        scorer = scorer_by_key_pass.get(row.get("id")) or _str(row.get("pass_recipient"))
        out.append(_event(row, "assist", f"para o gol de {scorer}" if scorer else ""))

    card_rows = df[col(df, "foul_committed_card").notna() | col(df, "bad_behaviour_card").notna()]
    for _, row in card_rows.iterrows():
        card = _card_value(row)
        if card in _CARD_KINDS:
            origin = "falta" if _str(row.get("foul_committed_card")) else "comportamento"
            out.append(_event(row, _CARD_KINDS[card], origin))

    for _, row in df[_is_type(df, "Substitution")].iterrows():
        replacement = _str(row.get("substitution_replacement"))
        out.append(_event(row, "substitution", f"entra {replacement}"))

    return sorted(out, key=_sort_key)


# --------------------------------------------------------------------------- timeline para o prompt


def build_timeline(df: pd.DataFrame, detail: Literal["basic", "full"] = "basic") -> list[str]:
    """Linhas compactas para o prompt. `basic` = eventos principais; `full` acrescenta finalizações (resultado
    e xG), passes para finalização e faltas (usada na narração técnica)."""
    if detail not in ("basic", "full"):
        raise InvalidInputError(f"detail deve ser 'basic' ou 'full', não {detail!r}")
    items = extract_key_events(df)
    if detail == "full":
        regular = df[col(df, "period") <= REGULAR_PERIODS]
        for _, row in regular[_is_type(regular, "Shot")].iterrows():
            xg = row.get("shot_statsbomb_xg")
            parts = [str(row.get("shot_outcome"))]
            if row.get("shot_type") == "Penalty":
                parts.append("pênalti")
            if isinstance(xg, (int, float)) and not np.isnan(xg):
                parts.append(f"xG {xg:.2f}")
            items.append(_event(row, "shot", ", ".join(parts)))
        for _, row in regular[_is_type(regular, "Pass") & is_true(col(regular, "pass_shot_assist"))].iterrows():
            recipient = _str(row.get("pass_recipient"))
            items.append(_event(row, "shot_assist", f"para {recipient}" if recipient else ""))
        for _, row in regular[_is_type(regular, "Foul Committed")].iterrows():
            items.append(_event(row, "foul", "cometida"))
        items.sort(key=_sort_key)
    return [e.to_line() for e in items]


# --------------------------------------------------------------------------- filtros


def _category_mask(df: pd.DataFrame, category: str) -> pd.Series:
    cat = normalize(category)
    if cat == "gols":
        return (_goal_shots(df) & (col(df, "period") <= REGULAR_PERIODS)) | _is_type(df, "Own Goal Against")
    if cat == "cartoes":
        return col(df, "foul_committed_card").notna() | col(df, "bad_behaviour_card").notna()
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


def filter_events(
    df: pd.DataFrame,
    types: str | Iterable[str] | None = None,
    team: str | None = None,
    player: str | None = None,
    period: int | None = None,
) -> pd.DataFrame:
    """Filtra eventos por categorias amigáveis (gols, cartões, finalizações, passes, faltas, substituições),
    time (substring sem acento), jogador (substring sem acento) e período."""
    mask = pd.Series(True, index=df.index)
    if types:
        if isinstance(types, str):
            types = [types]
        type_mask = pd.Series(False, index=df.index)
        for t in types:
            type_mask |= _category_mask(df, t)
        mask &= type_mask
    if team:
        q = normalize(team)
        mask &= col(df, "team").map(lambda v: q in normalize(v))
    if player:
        q = normalize(player)
        mask &= col(df, "player").map(lambda v: q in normalize(v))
    if period is not None:
        if _int(period, -1) not in PERIOD_LABELS:
            raise InvalidInputError(f"Período inválido: {period!r}. Use 1 a 5.")
        mask &= col(df, "period") == int(period)
    return df[mask.astype(bool)]
