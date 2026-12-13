from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.auth import DatabaseSession, require_committee
from backend.conflicts import conflict_for
from backend.plates import normalise_plate
from backend.registry_fields import DatabaseId, Plate
from backend.schema import Household, Vehicle

VEHICLE_CONFLICTS = {
    "uq_vehicles_plate_normalised": "this plate is already registered",
    "fk_events_matched_vehicle_id_vehicles": "vehicle has gate events; deactivate it instead",
}

router = APIRouter(prefix="/vehicles", dependencies=[Depends(require_committee)])


class VehicleFields(BaseModel):
    household_id: DatabaseId
    plate: Plate
    is_active: bool = True


class VehicleView(VehicleFields):
    model_config = ConfigDict(from_attributes=True)

    id: int
    plate_normalised: str


def find_vehicle(database: Session, vehicle_id: int) -> Vehicle:
    vehicle = database.get(Vehicle, vehicle_id)
    if vehicle is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "vehicle not found")
    return vehicle


def require_household_exists(database: Session, household_id: int) -> None:
    if database.get(Household, household_id, with_for_update={"read": True}) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "household not found")


def apply_vehicle_fields(database: Session, vehicle: Vehicle, fields: VehicleFields) -> None:
    require_household_exists(database, fields.household_id)
    vehicle.household_id = fields.household_id
    vehicle.plate = fields.plate
    vehicle.plate_normalised = normalise_plate(fields.plate)
    vehicle.is_active = fields.is_active


def commit_vehicle_change(database: Session) -> None:
    try:
        database.commit()
    except IntegrityError as error:
        database.rollback()
        raise conflict_for(error, VEHICLE_CONFLICTS) from error


@router.post("", status_code=status.HTTP_201_CREATED)
def create_vehicle(fields: VehicleFields, database: DatabaseSession) -> VehicleView:
    vehicle = Vehicle()
    apply_vehicle_fields(database, vehicle, fields)
    database.add(vehicle)
    commit_vehicle_change(database)
    return VehicleView.model_validate(vehicle)


@router.get("")
def list_vehicles(
    database: DatabaseSession, household_id: DatabaseId | None = None
) -> list[VehicleView]:
    query = select(Vehicle).order_by(Vehicle.plate_normalised)
    if household_id is not None:
        query = query.where(Vehicle.household_id == household_id)
    return [VehicleView.model_validate(vehicle) for vehicle in database.scalars(query)]


@router.get("/{vehicle_id}")
def get_vehicle(vehicle_id: DatabaseId, database: DatabaseSession) -> VehicleView:
    return VehicleView.model_validate(find_vehicle(database, vehicle_id))


@router.put("/{vehicle_id}")
def replace_vehicle(
    vehicle_id: DatabaseId, fields: VehicleFields, database: DatabaseSession
) -> VehicleView:
    vehicle = find_vehicle(database, vehicle_id)
    apply_vehicle_fields(database, vehicle, fields)
    commit_vehicle_change(database)
    return VehicleView.model_validate(vehicle)


@router.delete("/{vehicle_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_vehicle(vehicle_id: DatabaseId, database: DatabaseSession) -> None:
    database.delete(find_vehicle(database, vehicle_id))
    commit_vehicle_change(database)
