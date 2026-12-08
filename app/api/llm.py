"""Cliente do LLM (Groq via SDK openai) e as funções de sumarização e narração da API."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from openai import OpenAI

from app.core.config import Settings, get_settings
from app.core.context import build_match_context
from app.core.events import KeyEvent
from app.core.exceptions import ExternalServiceError
from app.core.llm_errors import llm_errors
from app.core.prompts import SUMMARY_PROMPT, narration_spec
from app.core.statsbomb_client import MatchInfo


def get_client(settings: Settings) -> OpenAI:
    return OpenAI(api_key=settings.require_api_key(), base_url=settings.base_url)


@dataclass
class LLMClient:
    """Envolve o cliente openai (Groq) e converte os erros do provedor em ExternalServiceError."""

    client: Any
    model: str
    temperature: float
    max_tokens: int

    def generate(self, system: str, user: str, attempts: int = 2) -> str:
        # Tenta de novo só se o modelo devolver texto vazio. Poucas tentativas: o plano gratuito do Groq limita os
        # tokens por minuto, e cada tentativa pode gastar até `max_tokens`.
        finish_reason = None
        for _ in range(attempts):
            with llm_errors():
                resp = self.client.chat.completions.create(
                    model=self.model,
                    temperature=self.temperature,
                    max_completion_tokens=self.max_tokens,
                    messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                )
            if not resp.choices:
                continue
            choice = resp.choices[0]
            finish_reason = choice.finish_reason
            text = (choice.message.content or "").strip()
            if text:
                return text
        hint = " (limite de tokens atingido; aumente LLM_MAX_TOKENS)" if finish_reason == "length" else ""
        raise ExternalServiceError(f"O LLM devolveu uma resposta vazia{hint}.")


@lru_cache(maxsize=4)
def _cached_llm(settings: Settings) -> LLMClient:
    return LLMClient(get_client(settings), settings.model_name, settings.temperature, settings.max_tokens)


def get_llm() -> LLMClient:
    """Dependência FastAPI. Sem chave, lança ConfigError (→ 503) só nos endpoints que usam o LLM."""
    return _cached_llm(get_settings())


def summarize_match(
    match_id: int,
    llm: LLMClient,
    competition_id: int | None = None,
    season_id: int | None = None,
) -> tuple[MatchInfo, list[KeyEvent], str]:
    info, key_events, context = build_match_context(match_id, "basic", competition_id, season_id)
    return info, key_events, llm.generate(SUMMARY_PROMPT, context)


def narrate_match(
    match_id: int,
    style: str,
    llm: LLMClient,
    competition_id: int | None = None,
    season_id: int | None = None,
) -> tuple[MatchInfo, str]:
    system, detail = narration_spec(style)
    info, _, context = build_match_context(match_id, detail, competition_id, season_id)
    return info, llm.generate(system, context)
