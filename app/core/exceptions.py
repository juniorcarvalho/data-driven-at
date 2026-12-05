"""Exceções de domínio do AT."""


class ConfigError(Exception):
    pass


class MatchNotFoundError(Exception):
    pass


class PlayerNotFoundError(Exception):
    def __init__(self, message: str, suggestions: list[str] | None = None):
        super().__init__(message)
        self.suggestions: list[str] = list(suggestions or [])


class ExternalServiceError(Exception):
    pass


class InvalidInputError(Exception):
    pass
