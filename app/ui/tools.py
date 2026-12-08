"""Tools do agente ReAct. Cada instância fica presa a uma partida (match_id)."""

from __future__ import annotations

import json
from typing import Annotated, Any, Literal

import pandas as pd
from langchain_core.tools import BaseTool
from pydantic import BaseModel, Field

from app.core import events as ev
from app.core import statsbomb_client as client
from app.core.context import build_match_context
from app.core.exceptions import ATError, PlayerNotFoundError
from app.core.players import METRICS, compare_players, match_players, player_profile, rank_players, resolve_player

MAX_ROWS = 30

EVENT_COLUMNS = [
    "minute",
    "second",
    "period",
    "team",
    "player",
    "type",
    "pass_recipient",
    "pass_outcome",
    "shot_outcome",
    "shot_type",
    "shot_statsbomb_xg",
    "foul_committed_card",
    "bad_behaviour_card",
    "substitution_replacement",
]

Periodo = Annotated[
    int | None,
    Field(
        ge=1,
        le=5,
        description="Período: 1 = primeiro tempo, 2 = segundo tempo, 3/4 = prorrogação. Omita para o jogo inteiro.",
    ),
]
Categoria = Literal[ev.EVENT_CATEGORIES]
Metrica = Literal[METRICS]


def _json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, default=str, separators=(",", ":"))


def _erro(e: Exception) -> str:
    msg = f"ERRO: {e}"
    if isinstance(e, PlayerNotFoundError) and e.suggestions:
        msg += f" Sugestões: {', '.join(e.suggestions)}"
    return msg


def event_rows(df: pd.DataFrame, limit: int | None = None) -> list[dict[str, Any]]:
    """Linhas compactas (só colunas relevantes e não nulas) para a tool e para exibição."""
    cols = [c for c in EVENT_COLUMNS if c in df.columns]
    view = df[cols] if limit is None else df[cols].head(limit)
    return [{k: v for k, v in row.items() if pd.notna(v)} for row in view.to_dict(orient="records")]


class _MatchTool(BaseTool):
    match_id: int

    def _run(self, *args: Any, **kwargs: Any) -> str:
        try:
            return self._consultar(*args, **kwargs)
        except ATError as e:
            return _erro(e)

    def _consultar(self, *args: Any, **kwargs: Any) -> str:
        raise NotImplementedError

    def _resolve(self, nome: str) -> str:
        return resolve_player(nome, match_players(self.match_id)).name


class ConsultarEventosInput(BaseModel):
    tipo: Categoria = Field(description="Categoria de evento a consultar")
    jogador: str | None = Field(default=None, description="Filtra por jogador (nome, apelido ou sobrenome)")
    time: str | None = Field(default=None, description="Filtra por time (nome em inglês, ex.: France)")
    periodo: Periodo = None


class ConsultarEventosTool(_MatchTool):
    name: str = "consultar_eventos"
    description: str = (
        "Lista eventos da partida por categoria (gols, cartões, finalizações, passes, faltas, substituições ou todos), "
        f"com filtros opcionais de jogador, time e período. Devolve o total e no máximo {MAX_ROWS} eventos. "
        "Sem período, considera só o tempo regular (período 5 = disputa de pênaltis). Gols contra contam para o "
        "time beneficiado no filtro de time."
    )
    args_schema: type[BaseModel] = ConsultarEventosInput

    def _consultar(self, tipo: str, jogador: str | None = None, time: str | None = None, periodo: int | None = None):
        df = client.load_events(self.match_id)
        jogador = self._resolve(jogador) if jogador else None
        found = ev.filter_events(df, types=tipo, team=time, player=jogador, period=periodo)
        return _json(
            {"total": len(found), "mostrando": min(len(found), MAX_ROWS), "eventos": event_rows(found, MAX_ROWS)}
        )


class RankingInput(BaseModel):
    metrica: Metrica = Field(description="Métrica usada para ordenar os jogadores")
    periodo: Periodo = None
    time: str | None = Field(default=None, description="Restringe a um time (nome em inglês, ex.: Croatia)")
    top_n: int = Field(default=5, ge=1, le=30, description="Quantos jogadores devolver")


class RankingJogadoresTool(_MatchTool):
    name: str = "ranking_jogadores"
    description: str = (
        "Ranking dos jogadores da partida por uma métrica (ex.: quem deu mais passes, quem mais finalizou), "
        "opcionalmente só em um período ou de um time. Empatados dividem a posição e vêm com empatado=true."
    )
    args_schema: type[BaseModel] = RankingInput

    def _consultar(self, metrica: str, periodo: int | None = None, time: str | None = None, top_n: int = 5) -> str:
        ranking = rank_players(client.load_events(self.match_id), metrica, period=periodo, team=time, top_n=top_n)
        return _json({"metrica": metrica, "periodo": periodo, "ranking": ranking})


class CompararInput(BaseModel):
    jogador_a: str = Field(description="Primeiro jogador")
    jogador_b: str = Field(description="Segundo jogador")
    periodo: Periodo = None


class CompararJogadoresTool(_MatchTool):
    name: str = "comparar_jogadores"
    description: str = "Compara as estatísticas de dois jogadores na partida, lado a lado, com a diferença por métrica."
    args_schema: type[BaseModel] = CompararInput

    def _consultar(self, jogador_a: str, jogador_b: str, periodo: int | None = None) -> str:
        return _json(compare_players(self.match_id, jogador_a, jogador_b, period=periodo))


class PerfilInput(BaseModel):
    jogador: str = Field(description="Nome, apelido ou sobrenome do jogador")


class PerfilJogadorTool(_MatchTool):
    name: str = "perfil_jogador"
    description: str = "Perfil do jogador na partida: time, camisa, posições, minutos jogados e estatísticas completas."
    args_schema: type[BaseModel] = PerfilInput

    def _consultar(self, jogador: str) -> str:
        return _json(player_profile(self.match_id, jogador).to_dict())


class SemArgumentos(BaseModel):
    pass


class ResumoPartidaTool(_MatchTool):
    name: str = "resumo_partida"
    description: str = "Placar final e eventos principais (gols, assistências, cartões, substituições) da partida."
    args_schema: type[BaseModel] = SemArgumentos

    def _consultar(self) -> str:
        return build_match_context(self.match_id)[2]


class ListarJogadoresInput(BaseModel):
    time: str | None = Field(default=None, description="Restringe a um time (nome em inglês)")


class ListarJogadoresTool(_MatchTool):
    name: str = "listar_jogadores"
    description: str = (
        "Lista os jogadores da partida (nome completo, apelido, time, camisa e se entrou em campo). "
        "Use para descobrir o nome exato quando o nome informado for ambíguo ou não for encontrado."
    )
    args_schema: type[BaseModel] = ListarJogadoresInput

    def _consultar(self, time: str | None = None) -> str:
        players = match_players(self.match_id)
        if time:
            players = [p for p in players if ev.normalize(time) in ev.normalize(p.team)]
        rows = [
            {"nome": p.name, "apelido": p.nickname, "time": p.team, "camisa": p.jersey_number, "jogou": p.played}
            for p in players
        ]
        return _json(rows)


def get_tools(match_id: int) -> list[BaseTool]:
    return [
        cls(match_id=int(match_id))
        for cls in (
            ConsultarEventosTool,
            RankingJogadoresTool,
            CompararJogadoresTool,
            PerfilJogadorTool,
            ResumoPartidaTool,
            ListarJogadoresTool,
        )
    ]
