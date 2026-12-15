import pytest

from backend.allowlist.snapshot import EMPTY_ALLOWLIST, AllowlistSnapshot
from backend.allowlist.store import SqliteAllowlistStore


@pytest.fixture
def store(tmp_path) -> SqliteAllowlistStore:
    return SqliteAllowlistStore(tmp_path / "allowlist.sqlite3")


def test_a_store_that_never_synced_loads_an_empty_allowlist(store):
    assert store.load() == EMPTY_ALLOWLIST


def test_a_saved_allowlist_loads_back_after_a_restart(tmp_path, store):
    saved = AllowlistSnapshot(entity_tag='"v1"', plates=("ABC1234", "WXY1234"))
    store.save(saved)

    assert SqliteAllowlistStore(tmp_path / "allowlist.sqlite3").load() == saved


def test_saving_replaces_the_previous_allowlist(store):
    store.save(AllowlistSnapshot(entity_tag='"v1"', plates=("ABC1234", "WXY1234")))
    store.save(AllowlistSnapshot(entity_tag='"v2"', plates=("ABC1234",)))

    assert store.load() == AllowlistSnapshot(entity_tag='"v2"', plates=("ABC1234",))


def test_saving_an_empty_allowlist_keeps_it_empty_with_its_version(store):
    store.save(AllowlistSnapshot(entity_tag='"v1"', plates=("ABC1234",)))
    store.save(AllowlistSnapshot(entity_tag='"empty"', plates=()))

    assert store.load() == AllowlistSnapshot(entity_tag='"empty"', plates=())


def test_saving_a_list_that_did_not_come_from_the_api_is_refused(store):
    with pytest.raises(ValueError, match="entity tag"):
        store.save(EMPTY_ALLOWLIST)
