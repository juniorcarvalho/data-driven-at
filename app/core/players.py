"""Jogadores: lista, busca por nome, minutos, estatísticas, perfil, ranking e comparação (determinísticos)."""

from __future__ import annotations

import difflib
from collections.abc import Iterable
from dataclasses import asdict, dataclass, fields
from typing import Any

import pandas as pd

from app.core import statsbomb_client as client
from app.core.events import (
    ON_TARGET,
    card_mask,
    col,
    contains,
    is_true,
    normalize,
    opt_str,
    regular_time,
    scope_periods,
)
from app.core.exceptions import InvalidInputError, PlayerNotFoundError

TACKLE_WON = {"Won", "Success In Play", "Success Out"}


@dataclass(frozen=True)
class PlayerRef:
    name: str
    nickname: str | None
    team: str
    jersey_number: int | None
    played: bool

    @property
    def display_name(self) -> str:
        return self.nickname or self.name

    def to_dict(self) -> dict[str, Any]:
        return asdict(self) | {"display_name": self.display_name}


def _positions(row: Any) -> list[dict[str, Any]]:
    pos = row.get("positions") if hasattr(row, "get") else None
    return list(pos) if isinstance(pos, (list, tuple)) else []


def list_players(df_events: pd.DataFrame, lineups: dict[str, pd.DataFrame]) -> list[PlayerRef]:
    in_events = set(col(df_events, "player").dropna())
    out: list[PlayerRef] = []
    for team, df in lineups.items():
        for _, row in df.iterrows():
            name = str(row["player_name"])
            jersey = row.get("jersey_number")
            out.append(
                PlayerRef(
                    name=name,
                    nickname=opt_str(row.get("player_nickname")),
                    team=team,
                    jersey_number=int(jersey) if pd.notna(jersey) else None,
                    played=bool(_positions(row)) or name in in_events,
                )
            )
    return out


def match_players(match_id: int) -> list[PlayerRef]:
    return list_players(client.load_events(match_id), client.load_lineups(match_id))


def resolve_player(query: str, players: Iterable[PlayerRef]) -> PlayerRef:
    players = list(players)
    q = normalize(query)
    if not q:
        raise PlayerNotFoundError("Informe o nome de um jogador.", [p.name for p in players[:5]])

    exact = [p for p in players if q in (normalize(p.name), normalize(p.nickname))]
    if len(exact) == 1:
        return exact[0]

    candidates = exact or [
        p
        for p in players
        if q in normalize(p.name) or q in normalize(p.nickname) or q == normalize(p.name).split(" ")[-1]
    ]
    if len(candidates) == 1:
        return candidates[0]

    if candidates:
        names = [p.name for p in candidates][:5]
        raise PlayerNotFoundError(f"'{query}' é ambíguo: {len(candidates)} jogadores correspondem.", names)

    by_norm: dict[str, str] = {}
    for p in players:
        by_norm.setdefault(normalize(p.name), p.name)
        if p.nickname:
            by_norm.setdefault(normalize(p.nickname), p.name)
    close = difflib.get_close_matches(q, list(by_norm), n=10, cutoff=0.5)
    suggestions = list(dict.fromkeys(by_norm[c] for c in close))[:5]
    raise PlayerNotFoundError(f"Jogador '{query}' não encontrado nesta partida.", suggestions)


def _clock_to_seconds(clock: Any) -> int | None:
    if not isinstance(clock, str) or ":" not in clock:
        return None
    mm, ss = clock.split(":", 1)
    return int(mm) * 60 + int(ss)


def match_end_seconds(df: pd.DataFrame) -> int:
    regular = regular_time(df)
    ends = regular[col(regular, "type") == "Half End"]
    base = ends if not ends.empty else regular
    if base.empty:
        return 0
    return int((base["minute"] * 60 + base["second"]).max())


def minutes_played(player_lineup_row: Any, match_end: int) -> int:
    positions = _positions(player_lineup_row)
    if not positions:
        return 0
    start = _clock_to_seconds(positions[0].get("from")) or 0
    end = _clock_to_seconds(positions[-1].get("to"))
    if end is None:
        end = match_end
    return max(0, round((end - start) / 60))


def _lineup_index(lineups: dict[str, pd.DataFrame]) -> dict[str, pd.Series]:
    index: dict[str, pd.Series] = {}
    for df in lineups.values():
        for _, row in df.iterrows():
            index.setdefault(row["player_name"], row)
    return index


@dataclass
class PlayerStats:
    passes: int = 0
    passes_completos: int = 0
    precisao_passes_pct: float = 0.0
    finalizacoes: int = 0
    finalizacoes_no_alvo: int = 0
    gols: int = 0
    xg: float = 0.0
    assistencias: int = 0
    passes_para_finalizacao: int = 0
    desarmes: int = 0
    desarmes_vencidos: int = 0
    interceptacoes: int = 0
    faltas_cometidas: int = 0
    faltas_sofridas: int = 0
    cartoes: int = 0
    minutos_jogados: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


METRICS = tuple(f.name for f in fields(PlayerStats) if f.name != "minutos_jogados")


def _stats_from(ev: pd.DataFrame) -> PlayerStats:
    t = col(ev, "type")
    passes = ev[t == "Pass"]
    shots = ev[t == "Shot"]
    tackles = ev[(t == "Duel") & (col(ev, "duel_type") == "Tackle")]
    n_pass = len(passes)
    n_complete = int(col(passes, "pass_outcome").isna().sum())
    cards = int(card_mask(ev).sum())
    xg = pd.to_numeric(col(shots, "shot_statsbomb_xg"), errors="coerce").sum()
    return PlayerStats(
        passes=n_pass,
        passes_completos=n_complete,
        precisao_passes_pct=round(100 * n_complete / n_pass, 1) if n_pass else 0.0,
        finalizacoes=len(shots),
        finalizacoes_no_alvo=int(col(shots, "shot_outcome").isin(ON_TARGET).sum()),
        gols=int((col(shots, "shot_outcome") == "Goal").sum()),
        xg=round(float(xg), 3),
        assistencias=int(is_true(col(passes, "pass_goal_assist")).sum()),
        passes_para_finalizacao=int(is_true(col(passes, "pass_shot_assist")).sum()),
        desarmes=len(tackles),
        desarmes_vencidos=int(col(tackles, "duel_outcome").isin(TACKLE_WON).sum()),
        interceptacoes=int((t == "Interception").sum()),
        faltas_cometidas=int((t == "Foul Committed").sum()),
        faltas_sofridas=int((t == "Foul Won").sum()),
        cartoes=cards,
    )


def player_stats(
    df: pd.DataFrame,
    player: str,
    period: int | None = None,
    lineups: dict[str, pd.DataFrame] | None = None,
) -> PlayerStats:
    scoped = scope_periods(df, period)
    stats = _stats_from(scoped[col(scoped, "player") == player])
    if lineups is not None and period is None:
        stats.minutos_jogados = minutes_played(_lineup_index(lineups).get(player), match_end_seconds(df))
    return stats


def all_player_stats(
    df: pd.DataFrame,
    period: int | None = None,
    team: str | None = None,
    lineups: dict[str, pd.DataFrame] | None = None,
) -> pd.DataFrame:
    scoped = scope_periods(df, period)
    scoped = scoped[col(scoped, "player").notna()]
    if team:
        scoped = scoped[contains(col(scoped, "team"), team)]
    with_minutes = lineups is not None and period is None
    if with_minutes:
        lineup_rows, end = _lineup_index(lineups), match_end_seconds(df)
    rows = []
    for (player, team_name), ev in scoped.groupby(["player", "team"], sort=False):
        stats = _stats_from(ev)
        if with_minutes:
            stats.minutos_jogados = minutes_played(lineup_rows.get(player), end)
        rows.append({"player": player, "team": team_name, **stats.to_dict()})
    return pd.DataFrame(rows, columns=["player", "team", *(f.name for f in fields(PlayerStats))])


def _check_metric(metric: str) -> str:
    if metric not in METRICS:
        raise InvalidInputError(f"Métrica desconhecida: {metric!r}. Use uma de: {', '.join(METRICS)}.")
    return metric


def top_rows(table: pd.DataFrame, metric: str, top_n: int) -> pd.DataFrame:
    """Top N com valor > 0 na métrica, mais quem empata com o último colocado (empate: ordem alfabética)."""
    top = table[table[metric] > 0].nlargest(top_n, metric, keep="all")
    return top.sort_values([metric, "player"], ascending=[False, True])


def rank_players(
    df: pd.DataFrame,
    metric: str,
    period: int | None = None,
    team: str | None = None,
    top_n: int = 5,
) -> list[dict[str, Any]]:
    _check_metric(metric)
    if top_n < 1:
        raise InvalidInputError("top_n deve ser >= 1.")
    table = top_rows(all_player_stats(df, period=period, team=team), metric, top_n)
    positions = table[metric].rank(method="min", ascending=False).astype(int)  # empatados: 1, 1, 3...
    tied = table[metric].duplicated(keep=False)
    return [
        {"posicao": int(pos), "jogador": r["player"], "time": r["team"], metric: r[metric], "empatado": bool(tie)}
        for pos, tie, (_, r) in zip(positions, tied, table.iterrows(), strict=True)
    ]


def compare_players(match_id: int, a: str, b: str, period: int | None = None) -> dict[str, Any]:
    """Compara dois jogadores da partida. Aceita nome, apelido ou sobrenome (resolvidos com `resolve_player`)."""
    refs = match_players(match_id)
    a, b = resolve_player(a, refs).name, resolve_player(b, refs).name
    df = client.load_events(match_id)
    sa = player_stats(df, a, period=period).to_dict()
    sb_ = player_stats(df, b, period=period).to_dict()
    metricas = {}
    for m in METRICS:
        diff = sa[m] - sb_[m]
        metricas[m] = {"a": sa[m], "b": sb_[m], "diferenca": round(diff, 3) if isinstance(diff, float) else diff}
    return {"jogador_a": a, "jogador_b": b, "periodo": period, "metricas": metricas}


@dataclass
class PlayerProfile:
    match_id: int
    player_name: str
    nickname: str | None
    team: str
    jersey_number: int | None
    positions: list[str]
    minutes_played: int
    stats: PlayerStats

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def player_profile(match_id: int, player_query: str) -> PlayerProfile:
    df = client.load_events(match_id)
    lineups = client.load_lineups(match_id)
    ref = resolve_player(player_query, match_players(match_id))
    row = _lineup_index(lineups).get(ref.name)
    positions = list(dict.fromkeys(p.get("position") for p in _positions(row) if p.get("position")))
    stats = player_stats(df, ref.name, lineups=lineups)
    return PlayerProfile(
        match_id=int(match_id),
        player_name=ref.name,
        nickname=ref.nickname,
        team=ref.team,
        jersey_number=ref.jersey_number,
        positions=positions,
        minutes_played=stats.minutos_jogados or 0,
        stats=stats,
    )
