import logging
from pathlib import Path

OWNER_ONLY_MODE = 0o600

logger = logging.getLogger("plate-recognition.files")


def create_owner_only_file(path: Path) -> None:
    if not path.exists():
        path.touch(mode=OWNER_ONLY_MODE)
    try:
        path.chmod(OWNER_ONLY_MODE)
    except OSError as error:
        logger.warning(
            "could not restrict %s to its owner (%s), using it as it is",
            path,
            type(error).__name__,
        )
