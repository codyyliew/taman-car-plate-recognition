from dataclasses import dataclass


@dataclass(frozen=True)
class AllowlistSnapshot:
    entity_tag: str | None
    plates: tuple[str, ...]


EMPTY_ALLOWLIST = AllowlistSnapshot(entity_tag=None, plates=())
