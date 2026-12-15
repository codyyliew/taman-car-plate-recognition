import logging
import socket
import sqlite3
from datetime import UTC, datetime

import pytest
from allowlist_api import DEVICE_KEY, FakeAllowlistApi, client_for

from backend.allowlist.snapshot import AllowlistSnapshot
from backend.allowlist.store import SqliteAllowlistStore
from backend.allowlist.sync import AllowlistSyncer, LiveAllowlist, run_allowlist_sync
from backend.gate_config import GateConfig
from backend.gate_decisions import VehicleRead, decide_gate_action
from backend.gate_rules import GateAction
from backend.gates import ConfiguredGate, configure_gates

RESIDENT_PLATE = "WXY1234"
OTHER_PLATE = "ABC9876"
SYNCED_AT = datetime(2026, 12, 15, 8, 0, tzinfo=UTC)
SYNC_INTERVAL_SECONDS = 30.0


@pytest.fixture
def resident_gate(three_gates) -> ConfiguredGate:
    return configure_gates([GateConfig.model_validate(three_gates[0])])[0]


@pytest.fixture
def api() -> FakeAllowlistApi:
    return FakeAllowlistApi([OTHER_PLATE, RESIDENT_PLATE])


@pytest.fixture
def store(tmp_path) -> SqliteAllowlistStore:
    return SqliteAllowlistStore(tmp_path / "allowlist.sqlite3")


def start_syncer(
    api: FakeAllowlistApi, store: SqliteAllowlistStore
) -> tuple[AllowlistSyncer, LiveAllowlist]:
    live = LiveAllowlist(store.load())
    return AllowlistSyncer(client_for(api), store, live, clock=lambda: SYNCED_AT), live


def gate_action_for(gate: ConfiguredGate, live: LiveAllowlist, plate: str) -> GateAction:
    vehicle_read = VehicleRead(plate, 0.97, b"\xff\xd8jpeg", SYNCED_AT)
    return decide_gate_action(gate, live.matcher, vehicle_read).action


def test_a_sync_applies_the_api_list_and_persists_it(api, store, resident_gate):
    syncer, live = start_syncer(api, store)
    syncer.sync_once()

    assert gate_action_for(resident_gate, live, RESIDENT_PLATE) == GateAction.OPEN
    assert store.load() == AllowlistSnapshot(api.entity_tag, (OTHER_PLATE, RESIDENT_PLATE))
    assert syncer.last_synced_at == SYNCED_AT


def test_an_unchanged_list_is_not_saved_again(api, store):
    syncer, _live = start_syncer(api, store)
    syncer.sync_once()
    saved = []
    store.save = saved.append

    syncer.sync_once()

    assert saved == []
    assert api.requests[-1].headers["If-None-Match"] == api.entity_tag


def test_a_successful_sync_is_logged_with_its_time(api, store, caplog):
    syncer, _live = start_syncer(api, store)
    with caplog.at_level(logging.INFO, logger="plate-recognition.allowlist"):
        syncer.sync_once()

    assert caplog.messages == ["allowlist synced at 2026-12-15T08:00:00+00:00: 2 registered plates"]


def test_decisions_never_call_the_network(api, store, resident_gate, monkeypatch):
    syncer, live = start_syncer(api, store)
    syncer.sync_once()
    requests_after_sync = len(api.requests)

    def refuse_network(*_args: object) -> None:
        raise AssertionError("the decision path opened a network connection")

    monkeypatch.setattr(socket.socket, "connect", refuse_network)
    actions = [gate_action_for(resident_gate, live, plate) for plate in [RESIDENT_PLATE] * 50]

    assert actions == [GateAction.OPEN] * 50
    assert len(api.requests) == requests_after_sync


def test_the_gate_keeps_deciding_with_the_last_list_when_the_api_is_unreachable(
    api, store, resident_gate, caplog
):
    syncer, live = start_syncer(api, store)
    syncer.sync_once()
    api.is_reachable = False
    api.plates = [OTHER_PLATE]

    with caplog.at_level(logging.WARNING, logger="plate-recognition.allowlist"):
        syncer.sync_once()

    assert gate_action_for(resident_gate, live, RESIDENT_PLATE) == GateAction.OPEN
    assert syncer.last_synced_at == SYNCED_AT
    assert "ConnectError" in caplog.text


def test_a_restart_while_the_api_is_unreachable_decides_with_the_saved_list(
    api, store, resident_gate
):
    first_run, _ = start_syncer(api, store)
    first_run.sync_once()
    api.is_reachable = False

    restarted, live = start_syncer(api, store)
    restarted.sync_once()

    assert gate_action_for(resident_gate, live, RESIDENT_PLATE) == GateAction.OPEN
    assert gate_action_for(resident_gate, live, "JKL5555") == GateAction.ALERT


def test_a_plate_removed_in_admin_stops_opening_after_the_next_sync(api, store, resident_gate):
    syncer, live = start_syncer(api, store)
    syncer.sync_once()
    assert gate_action_for(resident_gate, live, RESIDENT_PLATE) == GateAction.OPEN

    api.plates = [OTHER_PLATE]
    syncer.sync_once()

    assert gate_action_for(resident_gate, live, RESIDENT_PLATE) == GateAction.ALERT
    assert gate_action_for(resident_gate, live, OTHER_PLATE) == GateAction.OPEN
    assert store.load().plates == (OTHER_PLATE,)


def test_an_unreadable_plate_is_skipped_and_the_rest_of_the_list_applies(
    api, store, resident_gate, caplog
):
    syncer, live = start_syncer(api, store)
    syncer.sync_once()
    api.plates = ["???", OTHER_PLATE]

    with caplog.at_level(logging.ERROR, logger="plate-recognition.allowlist"):
        syncer.sync_once()

    assert gate_action_for(resident_gate, live, RESIDENT_PLATE) == GateAction.ALERT
    assert gate_action_for(resident_gate, live, OTHER_PLATE) == GateAction.OPEN
    assert store.load() == AllowlistSnapshot(api.entity_tag, (OTHER_PLATE,))
    assert caplog.messages == ["skipped 1 registered plates that are not valid plates"]


def test_a_saved_list_with_an_unreadable_plate_still_loads_the_rest(store, resident_gate):
    store.save(AllowlistSnapshot('"saved"', ("???", RESIDENT_PLATE)))

    live = LiveAllowlist(store.load())

    assert live.snapshot.plates == (RESIDENT_PLATE,)
    assert gate_action_for(resident_gate, live, RESIDENT_PLATE) == GateAction.OPEN


class FailingSaves:
    def __init__(self, store: SqliteAllowlistStore, failures: int) -> None:
        self._save = store.save
        self._failures_left = failures

    def save(self, snapshot: AllowlistSnapshot) -> None:
        if self._failures_left:
            self._failures_left -= 1
            raise sqlite3.OperationalError("disk I/O error")
        self._save(snapshot)


def test_a_failed_save_still_applies_removals_and_is_retried_next_sync(
    api, store, resident_gate, monkeypatch
):
    syncer, live = start_syncer(api, store)
    syncer.sync_once()
    api.plates = [OTHER_PLATE]
    monkeypatch.setattr(store, "save", FailingSaves(store, failures=1).save)

    syncer.sync_once()
    assert gate_action_for(resident_gate, live, RESIDENT_PLATE) == GateAction.ALERT

    syncer.sync_once()
    assert store.load() == AllowlistSnapshot(api.entity_tag, (OTHER_PLATE,))


def test_sync_logs_never_contain_the_device_key(api, store, caplog):
    syncer, _live = start_syncer(api, store)
    with caplog.at_level(logging.DEBUG):
        syncer.sync_once()
        api.is_reachable = False
        syncer.sync_once()

    assert DEVICE_KEY not in caplog.text


class StopAfterWaits:
    def __init__(self, waits_before_stop: int) -> None:
        self._waits_before_stop = waits_before_stop
        self.timeouts: list[float] = []

    def wait(self, timeout: float) -> bool:
        self.timeouts.append(timeout)
        return len(self.timeouts) >= self._waits_before_stop


def test_the_sync_loop_syncs_once_every_interval_until_stopped(api, store):
    syncer, _live = start_syncer(api, store)
    stop = StopAfterWaits(waits_before_stop=3)

    run_allowlist_sync(syncer, SYNC_INTERVAL_SECONDS, stop)

    assert stop.timeouts == [SYNC_INTERVAL_SECONDS] * 3
    assert len(api.requests) == 3


def test_a_removal_takes_effect_within_one_loop_interval(api, store, resident_gate):
    syncer, live = start_syncer(api, store)
    syncer.sync_once()
    api.plates = [OTHER_PLATE]
    stop = StopAfterWaits(waits_before_stop=1)

    run_allowlist_sync(syncer, SYNC_INTERVAL_SECONDS, stop)

    assert stop.timeouts == [SYNC_INTERVAL_SECONDS]
    assert gate_action_for(resident_gate, live, RESIDENT_PLATE) == GateAction.ALERT


class RaisingClient:
    def __init__(self, error: Exception) -> None:
        self._error = error
        self.fetches = 0

    def fetch(self, current: AllowlistSnapshot) -> AllowlistSnapshot:
        self.fetches += 1
        raise self._error


def test_the_sync_loop_survives_an_unexpected_error_and_logs_its_type(store, caplog):
    client = RaisingClient(RuntimeError("unexpected"))
    syncer = AllowlistSyncer(client, store, LiveAllowlist(store.load()))
    stop = StopAfterWaits(waits_before_stop=3)

    with caplog.at_level(logging.ERROR, logger="plate-recognition.allowlist"):
        run_allowlist_sync(syncer, SYNC_INTERVAL_SECONDS, stop)

    assert client.fetches == 3
    assert caplog.messages == ["allowlist sync crashed (RuntimeError), retrying next interval"] * 3
