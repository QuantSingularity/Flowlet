"""Domain errors. Each carries a stable machine code and an HTTP status."""


class DomainError(Exception):
    code = "DOMAIN_ERROR"
    status = 400

    def __init__(
        self,
        message: str = "",
        code: str = None,
        status: int = None,
        details: dict = None,
    ):
        super().__init__(message or self.__class__.__doc__ or self.code)
        self.details = details
        self.message = message or (self.__class__.__doc__ or self.code).strip()
        if code:
            self.code = code
        if status:
            self.status = status

    def to_dict(self) -> dict:
        err = {"code": self.code, "message": self.message}
        if self.details:
            err["details"] = self.details
        return {"error": err}


class InvalidAmount(DomainError):
    """The amount is not valid."""

    code = "INVALID_AMOUNT"
    status = 422


class InvalidCurrency(DomainError):
    """The currency is not a valid ISO-4217 code."""

    code = "INVALID_CURRENCY"
    status = 422


class CurrencyMismatch(DomainError):
    """The currencies involved do not match."""

    code = "CURRENCY_MISMATCH"
    status = 422


class UnbalancedEntry(DomainError):
    """Debits and credits do not balance for every currency."""

    code = "UNBALANCED_ENTRY"
    status = 422


class ImmutableRecord(DomainError):
    """Posted ledger records cannot be changed or deleted."""

    code = "IMMUTABLE_RECORD"
    status = 409


class InsufficientFunds(DomainError):
    """The wallet does not have enough funds."""

    code = "INSUFFICIENT_FUNDS"
    status = 422


class NotFound(DomainError):
    """The resource was not found."""

    code = "NOT_FOUND"
    status = 404


class Conflict(DomainError):
    """The request conflicts with the resource's current state."""

    code = "CONFLICT"
    status = 409


class Forbidden(DomainError):
    """You do not have permission to perform this action."""

    code = "FORBIDDEN"
    status = 403


class Unauthorized(DomainError):
    """Authentication is required."""

    code = "UNAUTHORIZED"
    status = 401


class ValidationFailed(DomainError):
    """The request is invalid."""

    code = "VALIDATION_FAILED"
    status = 422


class ConfigurationError(RuntimeError):
    """Raised at startup when configuration is unsafe for the environment."""
