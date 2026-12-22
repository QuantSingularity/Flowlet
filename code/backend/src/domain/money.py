"""Money in integer minor units.

All amounts inside the platform are ``int`` minor units plus an ISO-4217
currency code. Decimal strings are used only at the API boundary. Floats are
rejected outright.
"""

from decimal import Decimal, InvalidOperation

from .errors import InvalidAmount, InvalidCurrency

_ZERO_DECIMAL = {"JPY", "KRW", "VND", "CLP", "ISK", "XAF", "XOF", "UGX", "PYG"}
_THREE_DECIMAL = {"BHD", "KWD", "OMR", "JOD", "TND", "IQD", "LYD"}


def normalize_currency(currency: str) -> str:
    if not isinstance(currency, str):
        raise InvalidCurrency("Currency must be a 3-letter ISO-4217 code")
    code = currency.strip().upper()
    if len(code) != 3 or not code.isalpha():
        raise InvalidCurrency(f"'{currency}' is not a 3-letter ISO-4217 code")
    return code


def exponent(currency: str) -> int:
    code = normalize_currency(currency)
    if code in _ZERO_DECIMAL:
        return 0
    if code in _THREE_DECIMAL:
        return 3
    return 2


def to_minor(value, currency: str) -> int:
    """Convert a decimal amount (str, Decimal or int) to minor units.

    Raises InvalidAmount for floats, non-numbers, or more precision than the
    currency allows (``"10.001"`` EUR).
    """
    if isinstance(value, bool) or isinstance(value, float):
        raise InvalidAmount("Amounts must be strings or integers, never floats")
    try:
        amount = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise InvalidAmount(f"'{value}' is not a valid amount")
    if not amount.is_finite():
        raise InvalidAmount("Amount must be finite")
    scaled = amount.scaleb(exponent(currency))
    if scaled != scaled.to_integral_value():
        raise InvalidAmount(
            f"{currency} supports {exponent(currency)} decimal places"
        )
    return int(scaled)


def from_minor(amount_minor: int, currency: str) -> str:
    """Format minor units as a fixed-precision decimal string."""
    exp = exponent(currency)
    value = Decimal(int(amount_minor)).scaleb(-exp)
    return str(value.quantize(Decimal(1).scaleb(-exp)))


def positive_minor(value, currency: str) -> int:
    minor = to_minor(value, currency)
    if minor <= 0:
        raise InvalidAmount("Amount must be greater than zero")
    return minor
