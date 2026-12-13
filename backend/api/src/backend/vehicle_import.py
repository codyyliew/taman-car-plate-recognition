import csv
import io
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ValidationError, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.auth import DatabaseSession, require_committee
from backend.conflicts import conflict_for
from backend.households import HOUSEHOLD_CONFLICTS
from backend.plates import normalise_plate
from backend.registry_fields import ContactName, ContactPhone, Plate, Unit
from backend.schema import Household, Vehicle
from backend.vehicles import VEHICLE_CONFLICTS

MAX_IMPORT_BYTES = 1_000_000
REQUIRED_COLUMNS = frozenset({"unit", "plate"})
IMPORT_CONFLICTS = HOUSEHOLD_CONFLICTS | VEHICLE_CONFLICTS

router = APIRouter(prefix="/vehicles", dependencies=[Depends(require_committee)])


class ImportRow(BaseModel):
    unit: Unit
    plate: Plate
    contact_name: ContactName | None = None
    contact_phone: ContactPhone | None = None

    @field_validator("contact_name", "contact_phone", mode="before")
    @classmethod
    def blank_as_missing(cls, value: str | None) -> str | None:
        return value if value and value.strip() else None


class SkippedRow(BaseModel):
    row: int
    reason: str


class ImportReport(BaseModel):
    imported: int
    households_created: int
    skipped: list[SkippedRow]


class ImportBatch:
    def __init__(self, database: Session) -> None:
        self.database = database
        self.households = {h.unit: h for h in database.scalars(select(Household))}
        self.plate_rows = {plate: 0 for plate in database.scalars(select(Vehicle.plate_normalised))}
        self.report = ImportReport(imported=0, households_created=0, skipped=[])

    def skip(self, row: int, reason: str) -> None:
        self.report.skipped.append(SkippedRow(row=row, reason=reason))

    def household_for(self, entry: ImportRow) -> Household:
        household = self.households.get(entry.unit)
        if household is None:
            household = Household(
                unit=entry.unit, contact_name=entry.contact_name, contact_phone=entry.contact_phone
            )
            self.database.add(household)
            self.database.flush()
            self.households[entry.unit] = household
            self.report.households_created += 1
        return household

    def add(self, row: int, entry: ImportRow) -> None:
        plate_normalised = normalise_plate(entry.plate)
        earlier_row = self.plate_rows.get(plate_normalised)
        if earlier_row is not None:
            self.skip(row, duplicate_reason(plate_normalised, earlier_row))
            return
        self.plate_rows[plate_normalised] = row
        household = self.household_for(entry)
        self.database.add(
            Vehicle(household_id=household.id, plate=entry.plate, plate_normalised=plate_normalised)
        )
        self.report.imported += 1


def duplicate_reason(plate_normalised: str, earlier_row: int) -> str:
    if earlier_row == 0:
        return f"plate {plate_normalised} is already registered"
    return f"plate {plate_normalised} repeats row {earlier_row}"


def first_error(error: ValidationError) -> str:
    detail = error.errors()[0]
    field = ".".join(str(part) for part in detail["loc"])
    return f"{field}: {detail['msg']}"


async def read_csv_text(request: Request) -> str:
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > MAX_IMPORT_BYTES:
            raise HTTPException(
                status.HTTP_413_CONTENT_TOO_LARGE, f"CSV must be at most {MAX_IMPORT_BYTES} bytes"
            )
    try:
        return body.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "CSV must be UTF-8") from error


def read_rows(csv_text: str) -> csv.DictReader[str]:
    reader = csv.DictReader(io.StringIO(csv_text, newline=""))
    columns = {name.strip().lower() for name in reader.fieldnames or []}
    missing = sorted(REQUIRED_COLUMNS - columns)
    if missing:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, f"CSV header is missing: {', '.join(missing)}"
        )
    reader.fieldnames = [name.strip().lower() for name in reader.fieldnames or []]
    return reader


def import_rows(batch: ImportBatch, reader: csv.DictReader[str]) -> None:
    try:
        for values in reader:
            if None in values:
                batch.skip(reader.line_num, "row has more values than the header")
                continue
            try:
                entry = ImportRow.model_validate(values)
            except ValidationError as error:
                batch.skip(reader.line_num, first_error(error))
                continue
            batch.add(reader.line_num, entry)
    except csv.Error as error:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, f"CSV is malformed at line {reader.line_num}"
        ) from error


@router.post("/import")
def import_vehicles(
    csv_text: Annotated[str, Depends(read_csv_text)], database: DatabaseSession
) -> ImportReport:
    reader = read_rows(csv_text)
    batch = ImportBatch(database)
    try:
        import_rows(batch, reader)
        database.commit()
    except IntegrityError as error:
        database.rollback()
        raise conflict_for(error, IMPORT_CONFLICTS) from error
    return batch.report
