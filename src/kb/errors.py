"""Errors raised by the knowledge base; infrastructure errors are wrapped into these at the edge."""


class KbError(Exception):
    pass


class SourceError(KbError):
    pass


class SourceUnavailableError(SourceError):
    """The whole source cannot be read, so nothing in it may be treated as deleted."""


class InvalidRecordError(SourceError):
    def __init__(self, item_id: str, reason: str) -> None:
        super().__init__(f"{item_id}: {reason}")
        self.item_id = item_id
        self.reason = reason


class StoreError(KbError):
    pass


class SchemaOutdatedError(StoreError):
    pass


class ProviderError(KbError):
    pass
