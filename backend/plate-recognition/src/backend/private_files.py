import logging
import stat
from pathlib import Path

OWNER_ONLY_MODE = 0o600

logger = logging.getLogger("plate-recognition.files")


def is_owner_only(path: Path) -> bool:
    return stat.S_IMODE(path.stat().st_mode) & ~OWNER_ONLY_MODE == 0


def create_owner_only_file(path: Path) -> None:
    path.touch(mode=OWNER_ONLY_MODE)
    if is_owner_only(path):
        return
    try:
        path.chmod(OWNER_ONLY_MODE)
    except PermissionError:
        logger.warning("%s is readable by other accounts and is not ours to restrict", path)
