from collections.abc import Callable
from datetime import timedelta


def do_nothing() -> None:
    return None


class FakeSnapshotStore:
    def __init__(self) -> None:
        self.saved: dict[str, bytes] = {}
        self.before_save: Callable[[], object] = do_nothing
        self.unsignable_keys: set[str] = set()

    def save(self, key: str, jpeg: bytes) -> None:
        self.before_save()
        self.saved[key] = jpeg

    def delete(self, key: str) -> None:
        self.saved.pop(key, None)

    def signed_url_for(self, key: str, lifetime: timedelta) -> str:
        if key in self.unsignable_keys:
            raise RuntimeError("object storage is unreachable")
        return f"https://signed.test/{key}?expires-in={int(lifetime.total_seconds())}"
