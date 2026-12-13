from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.auth import DatabaseSession, require_committee
from backend.conflicts import conflict_for
from backend.registry_fields import ContactName, ContactPhone, DatabaseId, Unit
from backend.schema import Household

HOUSEHOLD_CONFLICTS = {
    "uq_households_unit": "a household with this unit already exists",
    "fk_vehicles_household_id_households": "household still has vehicles; remove them first",
}

router = APIRouter(prefix="/households", dependencies=[Depends(require_committee)])


class HouseholdFields(BaseModel):
    unit: Unit
    contact_name: ContactName | None = None
    contact_phone: ContactPhone | None = None


class HouseholdView(HouseholdFields):
    model_config = ConfigDict(from_attributes=True)

    id: int


def find_household(database: Session, household_id: int) -> Household:
    household = database.get(Household, household_id)
    if household is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "household not found")
    return household


def commit_household_change(database: Session) -> None:
    try:
        database.commit()
    except IntegrityError as error:
        database.rollback()
        raise conflict_for(error, HOUSEHOLD_CONFLICTS) from error


@router.post("", status_code=status.HTTP_201_CREATED)
def create_household(fields: HouseholdFields, database: DatabaseSession) -> HouseholdView:
    household = Household(**fields.model_dump())
    database.add(household)
    commit_household_change(database)
    return HouseholdView.model_validate(household)


@router.get("")
def list_households(database: DatabaseSession) -> list[HouseholdView]:
    households = database.scalars(select(Household).order_by(Household.unit))
    return [HouseholdView.model_validate(household) for household in households]


@router.get("/{household_id}")
def get_household(household_id: DatabaseId, database: DatabaseSession) -> HouseholdView:
    return HouseholdView.model_validate(find_household(database, household_id))


@router.put("/{household_id}")
def replace_household(
    household_id: DatabaseId, fields: HouseholdFields, database: DatabaseSession
) -> HouseholdView:
    household = find_household(database, household_id)
    for name, value in fields.model_dump().items():
        setattr(household, name, value)
    commit_household_change(database)
    return HouseholdView.model_validate(household)


@router.delete("/{household_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_household(household_id: DatabaseId, database: DatabaseSession) -> None:
    database.delete(find_household(database, household_id))
    commit_household_change(database)
