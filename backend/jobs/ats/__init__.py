from .ashby import AshbyAdapter
from .base import Adapter, BoardNotFound, NormalizedJob
from .greenhouse import GreenhouseAdapter
from .jsonld import JsonLdAdapter
from .lever import LeverAdapter
from .personio import PersonioAdapter
from .recruitee import RecruiteeAdapter
from .smartrecruiters import SmartRecruitersAdapter
from .workable import WorkableAdapter

ADAPTERS: dict[str, Adapter] = {
    a.name: a
    for a in (
        GreenhouseAdapter(), LeverAdapter(), AshbyAdapter(), PersonioAdapter(),
        SmartRecruitersAdapter(), RecruiteeAdapter(), WorkableAdapter(), JsonLdAdapter(),
    )
}


def get_adapter(ats: str) -> Adapter:
    try:
        return ADAPTERS[ats]
    except KeyError:
        raise ValueError(f"No adapter for ATS {ats!r}") from None


__all__ = ["ADAPTERS", "Adapter", "BoardNotFound", "NormalizedJob", "get_adapter"]
