"""Sanctions/PEP screening providers.

Only ``SimulatedScreeningProvider`` ships today. Its results always carry
``simulated: True`` and are never presented as a real compliance check. A
production configuration that would use it refuses to boot (see
``assert_production_safe``). Real providers (e.g. ComplyAdvantage,
Refinitiv World-Check, Dow Jones) plug in by implementing ``ScreeningProvider``.
"""

import os
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import List

from ..errors import ConfigurationError

# A tiny, obviously fictional watchlist so the sandbox can produce hits.
SIMULATED_WATCHLIST = (
    {
        "name": "Ivan Testovich Sanctioned",
        "list": "SIMULATED-SANCTIONS",
        "type": "sanctions",
    },
    {
        "name": "Acme Shell Holdings Ltd",
        "list": "SIMULATED-SANCTIONS",
        "type": "sanctions",
    },
    {"name": "Pat Example Politician", "list": "SIMULATED-PEP", "type": "pep"},
)
LIST_VERSION = "simulated-2026-12"


@dataclass
class ScreeningMatch:
    name: str
    list: str
    type: str
    score: float

    def to_dict(self):
        return {
            "name": self.name,
            "list": self.list,
            "type": self.type,
            "score": round(self.score, 3),
        }


@dataclass
class ScreeningResult:
    subject: str
    status: str  # clear | potential_match
    provider: str
    simulated: bool
    list_version: str
    matches: List[ScreeningMatch] = field(default_factory=list)
    screened_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    def to_dict(self):
        return {
            "subject": self.subject,
            "status": self.status,
            "provider": self.provider,
            "simulated": self.simulated,
            "list_version": self.list_version,
            "matches": [m.to_dict() for m in self.matches],
            "screened_at": self.screened_at,
        }


class ScreeningProvider:
    name = "base"
    simulated = False

    def screen(self, subject: str, subject_type: str = "person") -> ScreeningResult:
        raise NotImplementedError


def _norm(text: str) -> List[str]:
    text = (
        unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    )
    return [t for t in "".join(c if c.isalnum() else " " for c in text).split() if t]


class SimulatedScreeningProvider(ScreeningProvider):
    name = "simulated"
    simulated = True

    def screen(self, subject: str, subject_type: str = "person") -> ScreeningResult:
        tokens = set(_norm(subject))
        matches = []
        for entry in SIMULATED_WATCHLIST:
            target = set(_norm(entry["name"]))
            overlap = len(tokens & target) / max(len(target), 1)
            if overlap >= 0.66:
                matches.append(
                    ScreeningMatch(entry["name"], entry["list"], entry["type"], overlap)
                )
        return ScreeningResult(
            subject=subject,
            status="potential_match" if matches else "clear",
            provider=self.name,
            simulated=True,
            list_version=LIST_VERSION,
            matches=matches,
        )


def get_provider() -> ScreeningProvider:
    name = os.environ.get("SCREENING_PROVIDER", "simulated")
    if name == "simulated":
        return SimulatedScreeningProvider()
    raise ConfigurationError(
        f"Screening provider '{name}' is not available in this build"
    )


def assert_production_safe(app) -> None:
    """Refuse to start a production app that would present simulated compliance checks."""
    env = (app.config.get("ENV_NAME") or os.environ.get("FLASK_CONFIG") or "").lower()
    if env != "production" and not app.config.get("ENFORCE_PRODUCTION_SAFETY"):
        return
    if os.environ.get("SCREENING_PROVIDER", "simulated") == "simulated":
        raise ConfigurationError(
            "Production refuses the simulated screening provider. Configure SCREENING_PROVIDER "
            "with a real provider, or run a non-production configuration."
        )
    if os.environ.get("SANCTIONS_MOCK_MODE", "true").lower() in ("1", "true", "yes"):
        raise ConfigurationError(
            "Production refuses SANCTIONS_MOCK_MODE=true (v1 sanctions mock)."
        )
