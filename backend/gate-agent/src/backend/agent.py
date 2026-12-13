import logging

from backend.config import Settings, get_settings

logger = logging.getLogger("gate-agent")


def build_startup_message(settings: Settings) -> str:
    return f"gate-agent ready, api {settings.api_url}"


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    logger.info(build_startup_message(get_settings()))


if __name__ == "__main__":
    main()
