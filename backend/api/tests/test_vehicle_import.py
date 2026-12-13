import threading
import time
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from backend.schema import Household, Vehicle
from backend.vehicle_import import MAX_IMPORT_BYTES

HEADER = "unit,plate,contact_name,contact_phone\n"


def import_csv(client: TestClient, csv_text: str | bytes) -> httpx.Response:
    return client.post("/vehicles/import", content=csv_text, headers={"content-type": "text/csv"})


def plate_for(index: int) -> str:
    letters = "".join(chr(ord("A") + (index // 26**power) % 26) for power in range(3))
    return f"{letters} {index % 10000}"


def count(engine: Engine, model: type) -> int:
    with Session(engine) as database:
        return database.scalar(select(func.count()).select_from(model))


def test_import_of_1600_rows_completes_and_reports_skipped_rows(
    committee_client: TestClient, migrated_database: Engine
):
    rows = [f"Unit {index // 2},{plate_for(index)},Owner {index // 2},\n" for index in range(1600)]
    rows[10] = "Unit 900,WXY é1,,\n"
    rows[20] = f"Unit 901,{plate_for(5).lower()},,\n"
    started = time.monotonic()
    response = import_csv(committee_client, HEADER + "".join(rows))
    elapsed = time.monotonic() - started
    assert response.status_code == 200, response.text
    report = response.json()
    assert report["imported"] == 1598
    assert [skipped["row"] for skipped in report["skipped"]] == [12, 22]
    assert report["skipped"][1]["reason"] == f"plate {plate_for(5).replace(' ', '')} repeats row 7"
    assert count(migrated_database, Vehicle) == 1598
    assert count(migrated_database, Household) == report["households_created"] == 800
    assert elapsed < 30


def test_import_skips_plates_already_registered_and_reuses_households(
    committee_client: TestClient, migrated_database: Engine
):
    household = committee_client.post("/households", json={"unit": "A-1"}).json()["id"]
    committee_client.post("/vehicles", json={"household_id": household, "plate": "WXY1234"})
    report = import_csv(committee_client, HEADER + "A-1,wxy 1234,,\nA-1,ABC 1,,\n").json()
    assert report == {
        "imported": 1,
        "households_created": 0,
        "skipped": [{"row": 2, "reason": "plate WXY1234 is already registered"}],
    }
    with Session(migrated_database) as database:
        assert (
            database.scalar(select(Vehicle.household_id).where(Vehicle.plate_normalised == "ABC1"))
            == household
        )


@pytest.mark.parametrize(
    ("row", "reason_starts"),
    [
        (",WXY1,,", "unit:"),
        ("A-1,,,", "plate:"),
        ("A-1,WXY1,,,extra", "row has more values"),
        ("A-1", "row has fewer values"),
        ('"A\n1",WXY1,,', "unit:"),
        ('A-1,"WXY\n1",,', "plate:"),
    ],
)
def test_invalid_rows_are_skipped_with_a_reason(
    committee_client: TestClient, row: str, reason_starts: str
):
    report = import_csv(committee_client, HEADER + row + "\nB-2,ABC1,,\n").json()
    assert report["imported"] == 1
    assert report["skipped"][0]["row"] == 2
    assert report["skipped"][0]["reason"].startswith(reason_starts)


def test_header_is_matched_without_case_or_spaces_and_bom_is_ignored(committee_client: TestClient):
    response = import_csv(committee_client, "﻿ Unit , PLATE \nA-1,WXY1\n".encode())
    assert response.json()["imported"] == 1


@pytest.mark.parametrize(
    ("body", "status"),
    [
        (b"", 422),
        (b"unit,contact_name\nA-1,x\n", 422),
        (b"unit,plate\n\xff\xfe,WXY1\n", 422),
        (HEADER.encode() + b"A," * MAX_IMPORT_BYTES, 413),
        (b'unit,plate\nH1,"HHH1\nH2,HHH2\n', 422),
        (b"unit,plate,plate\nA-1,WXY1,ABC1\n", 422),
        (b"unit," + b"x" * 140_000 + b"\nA-1,WXY1\n", 422),
    ],
)
def test_unusable_file_is_refused_and_nothing_is_saved(
    committee_client: TestClient, migrated_database: Engine, body: bytes, status: int
):
    assert import_csv(committee_client, body).status_code == status
    assert count(migrated_database, Household) == 0


def test_concurrent_imports_of_the_same_rows_save_once_and_conflict_otherwise(
    committee_client: TestClient, migrated_database: Engine
):
    csv_text = HEADER + "".join(f"U{index},{plate_for(index)},,\n" for index in range(200))
    start = threading.Barrier(4)

    def import_after_barrier() -> int:
        start.wait()
        return import_csv(committee_client, csv_text).status_code

    with ThreadPoolExecutor(max_workers=4) as pool:
        statuses = sorted(pool.map(lambda _: import_after_barrier(), range(4)))
    assert statuses.count(200) >= 1
    assert set(statuses) <= {200, 409}
    assert count(migrated_database, Vehicle) == 200
