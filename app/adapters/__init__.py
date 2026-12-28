from typing import Protocol
from .commerce import Commerce
from .audit import Audit


class DomainAdapter(Protocol):
    allow_auto_action: bool

    def check(self, p, record, chunks, media) -> tuple[list, list]: ...


registry: dict[str, DomainAdapter] = {
    "commerce": Commerce(),
    **{d: Audit() for d in ("medical", "engineering", "civic")},
}
