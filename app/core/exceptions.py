"""Exceções de domínio do AT. Todas herdam de ATError, para quem consome capturar um único tipo."""


class ATError(Exception):
    pass


class ConfigError(ATError):
    pass


class MatchNotFoundError(ATError):
    pass


class PlayerNotFoundError(ATError):
    def __init__(self, message: str, suggestions: list[str] | None = None):
        super().__init__(message)
        self.suggestions: list[str] = list(suggestions or [])


class ExternalServiceError(ATError):
    pass


class InvalidInputError(ATError):
    pass
