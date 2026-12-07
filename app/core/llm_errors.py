"""Conversão dos erros do provedor do LLM (SDK openai, usado direto pela API e via LangChain pela UI)."""

from collections.abc import Iterator
from contextlib import contextmanager

import openai

from app.core.exceptions import ExternalServiceError


@contextmanager
def llm_errors() -> Iterator[None]:
    """Converte os erros do provedor em ExternalServiceError, com mensagem amigável."""
    try:
        yield
    except openai.AuthenticationError as e:
        raise ExternalServiceError("Chave da API inválida (GROQ_API_KEY).") from e
    except openai.RateLimitError as e:
        raise ExternalServiceError("Limite de requisições do Groq atingido. Tente novamente em instantes.") from e
    except openai.APIConnectionError as e:
        raise ExternalServiceError("Não foi possível conectar ao provedor do LLM.") from e
    except openai.APIError as e:
        raise ExternalServiceError(f"Erro do provedor do LLM: {e}") from e
