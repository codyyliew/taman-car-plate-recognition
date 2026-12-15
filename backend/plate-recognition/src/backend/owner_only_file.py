from pathlib import Path

OWNER_ONLY_MODE = 0o600


def create_owner_only_file(path: Path) -> None:
    path.touch(mode=OWNER_ONLY_MODE)
    path.chmod(OWNER_ONLY_MODE)
