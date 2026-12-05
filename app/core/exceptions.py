"""Exceções de domínio do AT."""


class ConfigError(Exception):
    """Configuração ausente ou inválida (ex.: GROQ_API_KEY)."""


class MatchNotFoundError(Exception):
    """Partida inexistente nos dados abertos do StatsBomb."""


class PlayerNotFoundError(Exception):
    """Jogador não encontrado (ou ambíguo) na partida; traz sugestões de nomes."""

    def __init__(self, message: str, suggestions: list[str] | None = None):
        super().__init__(message)
        self.suggestions: list[str] = list(suggestions or [])


class ExternalServiceError(Exception):
    """Falha em serviço externo (rede, LLM, rate limit)."""


class InvalidInputError(Exception):
    """Entrada inválida (métrica, categoria ou período desconhecidos, ID não positivo)."""
