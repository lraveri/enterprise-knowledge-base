"""Authorization: who is calling, and what they may read (system-design.md §6.3).

Every read goes through this service. Unknown or inactive callers are refused (A-16). Searches
receive a filter built here from the caller's current principals, and the SQL search applies it
inside the query, so no caller of the retrieval service can search without it.
"""

from datetime import date

from kb.models import Employee, ItemId
from kb.storage.repositories import ItemRepository, PrincipalRepository
from kb.storage.search import ChunkFilter


class AuthorizationService:
    def __init__(self, principals: PrincipalRepository, items: ItemRepository) -> None:
        self.principals = principals
        self.items = items

    def caller(self, email: str) -> Employee | None:
        """The active employee behind an email, read now; None means no access at all."""
        return self.principals.active_employee(email)

    def chunk_filter(self, caller: Employee, *, today: date, include_history: bool) -> ChunkFilter:
        return ChunkFilter(caller.principals(), today, include_history)

    def can_read(self, caller: Employee, item_id: ItemId) -> bool:
        return bool(self.items.readable_ids([item_id], caller.principals()))
