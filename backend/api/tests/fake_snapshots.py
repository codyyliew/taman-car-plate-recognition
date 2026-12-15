from datetime import timedelta


class FakeSnapshotStore:
    def __init__(self) -> None:
        self.saved: dict[str, bytes] = {}

    def save(self, key: str, jpeg: bytes) -> None:
        self.saved[key] = jpeg

    def signed_url_for(self, key: str, lifetime: timedelta) -> str:
        return f"https://signed.test/{key}?expires-in={int(lifetime.total_seconds())}"
