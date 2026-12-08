"""Agente ReAct: LLM + tools da partida + memória (InMemorySaver)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver

from app.core import statsbomb_client as client
from app.core.config import get_settings
from app.core.llm_errors import llm_errors
from app.core.prompts import TEAM_NAMES_RULE
from app.ui.chains import build_llm
from app.ui.tools import get_tools

SYSTEM_PROMPT = """Você é um analista de futebol que responde em português do Brasil sobre UMA partida específica.
Partida selecionada: {partida} (ID {match_id}). Placar final: {placar}.

Regras:
- Nunca invente números, nomes, minutos ou eventos: consulte sempre as ferramentas.
- "Primeiro tempo" = periodo=1; "segundo tempo" = periodo=2; sem menção de tempo, omita o período.
- Para "quem fez mais X", use ranking_jogadores com a métrica correspondente.
- Se o ranking marcar "empatado": true na primeira posição, cite todos os empatados, nunca só um deles.
- Nas ferramentas, use os nomes como no StatsBomb (times em inglês). {regra_times}
- Se o nome de um jogador for ambíguo ou não encontrado, use listar_jogadores e tente de novo com o nome completo.
- Se uma ferramenta devolver "ERRO:", explique o problema ao usuário sem inventar valores.
- Em perguntas de acompanhamento, use o histórico da conversa (ex.: "e ele?" se refere ao último jogador citado).
- Responda de forma direta e curta, em texto simples, sempre com os números que sustentam a resposta (ex.: 99 passes)."""


@dataclass
class Passo:
    acao: str
    entrada: dict
    observacao: str = ""


@dataclass
class RespostaAgente:
    texto: str
    passos: list[Passo] = field(default_factory=list)


def build_system_prompt(match_id: int) -> str:
    info = client.get_match_info(match_id)
    return SYSTEM_PROMPT.format(
        partida=f"{info.home_team} x {info.away_team}",
        match_id=info.match_id,
        placar=info.scoreline,
        regra_times=TEAM_NAMES_RULE,
    )


def build_agent(match_id: int, llm: Any = None, checkpointer: Any = None):
    """Monta o agente ReAct da partida. `llm` e `checkpointer` são opcionais (padrão: Groq e memória em RAM)."""
    return create_agent(
        model=llm if llm is not None else build_llm(get_settings()),
        tools=get_tools(match_id),
        checkpointer=checkpointer if checkpointer is not None else InMemorySaver(),
        system_prompt=build_system_prompt(match_id),
    )


def _extrair_passos(messages: list[Any]) -> list[Passo]:
    """Rastro ReAct (ação + observação) só do turno atual, pareando por tool_call_id."""
    ultimo = max((i for i, m in enumerate(messages) if isinstance(m, HumanMessage)), default=-1)
    passos: dict[str, Passo] = {}
    for m in messages[ultimo + 1 :]:
        if isinstance(m, AIMessage):
            for tc in m.tool_calls:
                passos[tc["id"]] = Passo(acao=tc["name"], entrada=tc["args"])
        elif isinstance(m, ToolMessage) and m.tool_call_id in passos:
            passos[m.tool_call_id].observacao = str(m.content)
    return list(passos.values())


def perguntar(agent, mensagem: str, thread_id: str) -> RespostaAgente:
    """Envia a mensagem ao agente; o thread_id seleciona o histórico (memória) da conversa."""
    config = {"configurable": {"thread_id": thread_id}}
    with llm_errors():
        resultado = agent.invoke({"messages": [{"role": "user", "content": mensagem}]}, config=config)
    msgs = resultado["messages"]
    return RespostaAgente(texto=msgs[-1].text, passos=_extrair_passos(msgs))
