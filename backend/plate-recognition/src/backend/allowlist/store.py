import json
import logging
import sqlite3
from contextlib import closing
from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from backend.allowlist.snapshot import EMPTY_ALLOWLIST, AllowlistSnapshot
from backend.owner_only_file import create_owner_only_file

CREATE_TABLE = (
    "CREATE TABLE IF NOT EXISTS allowlist ("
    "id INTEGER PRIMARY KEY CHECK (id = 1), entity_tag TEXT NOT NULL, plates TEXT NOT NULL)"
)
SELECT_SNAPSHOT = "SELECT entity_tag, plates FROM allowlist WHERE id = 1"
REPLACE_SNAPSHOT = "INSERT OR REPLACE INTO allowlist (id, entity_tag, plates) VALUES (1, ?, ?)"
STORED_PLATES = TypeAdapter(tuple[str, ...])
LOAD_FAILURES = (sqlite3.Error, OSError, ValidationError)

logger = logging.getLogger("plate-recognition.allowlist")


class SqliteAllowlistStore:
    def __init__(self, path: Path) -> None:
        self._path = path

    def _connect(self) -> sqlite3.Connection:
        create_owner_only_file(self._path)
        connection = sqlite3.connect(self._path)
        connection.execute(CREATE_TABLE)
        return connection

    def load(self) -> AllowlistSnapshot:
        with closing(self._connect()) as connection:
            row = connection.execute(SELECT_SNAPSHOT).fetchone()
        if row is None:
            return EMPTY_ALLOWLIST
        entity_tag, plates = row
        return AllowlistSnapshot(entity_tag=entity_tag, plates=STORED_PLATES.validate_json(plates))

    def save(self, snapshot: AllowlistSnapshot) -> None:
        if snapshot.entity_tag is None:
            raise ValueError("an allowlist without an entity tag did not come from the api")
        with closing(self._connect()) as connection, connection:
            connection.execute(REPLACE_SNAPSHOT, (snapshot.entity_tag, json.dumps(snapshot.plates)))


def load_saved_or_empty(store: SqliteAllowlistStore) -> AllowlistSnapshot:
    try:
        return store.load()
    except LOAD_FAILURES as error:
        logger.error(
            "could not load the saved allowlist (%s), starting with an empty list",
            type(error).__name__,
        )
        return EMPTY_ALLOWLIST
