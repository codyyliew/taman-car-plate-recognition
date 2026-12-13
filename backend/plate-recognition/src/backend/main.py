import logging

from backend.config import Settings, get_settings
from backend.gates import configure_gates, describe_gate

logger = logging.getLogger("plate-recognition")


def build_startup_message(settings: Settings) -> str:
    return f"plate-recognition ready, api {settings.api_url}"


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = get_settings()
    for gate in configure_gates(settings.gates):
        logger.info(describe_gate(gate))
    logger.info(build_startup_message(settings))


if __name__ == "__main__":
    main()
