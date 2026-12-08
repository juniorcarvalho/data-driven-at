"""LangChain: LLM e chains de sumarização e narração (prompt | llm | parser)."""

from __future__ import annotations

from typing import Any

from langchain_core.messages import SystemMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import Runnable
from langchain_openai import ChatOpenAI

from app.core.config import Settings
from app.core.context import build_match_context
from app.core.llm_errors import llm_errors
from app.core.prompts import SUMMARY_PROMPT, narration_spec


def build_llm(settings: Settings) -> ChatOpenAI:
    """Cria o cliente do LLM (Groq, via API compatível com OpenAI)."""
    return ChatOpenAI(
        model=settings.model_name,
        temperature=settings.temperature,
        max_tokens=settings.max_tokens,
        api_key=settings.require_api_key(),
        base_url=settings.base_url,
    )


def build_chain(system_prompt: str, llm: Any) -> Runnable:
    # SystemMessage não é template: o prompt fixo pode conter chaves sem escape.
    prompt = ChatPromptTemplate.from_messages([SystemMessage(content=system_prompt), ("human", "{contexto}")])
    return prompt | llm | StrOutputParser()


def _run(
    llm: Any, system_prompt: str, detail: str, match_id: int, competition_id: int | None, season_id: int | None
) -> str:
    _, _, contexto = build_match_context(match_id, detail, competition_id, season_id)
    with llm_errors():
        return build_chain(system_prompt, llm).invoke({"contexto": contexto}).strip()


def run_summary(llm: Any, match_id: int, competition_id: int | None = None, season_id: int | None = None) -> str:
    return _run(llm, SUMMARY_PROMPT, "basic", match_id, competition_id, season_id)


def run_narration(
    llm: Any,
    match_id: int,
    style: str,
    competition_id: int | None = None,
    season_id: int | None = None,
) -> str:
    system, detail = narration_spec(style)  # valida o estilo antes de carregar dados
    return _run(llm, system, detail, match_id, competition_id, season_id)
