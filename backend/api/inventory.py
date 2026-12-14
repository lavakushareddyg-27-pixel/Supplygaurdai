from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request

from backend.auth.routes import CurrentUser, Database, check_origin
from backend.models import Role
from backend.schemas.catalog import Page
from backend.schemas.inventory import (
    MAX_UNITS, HistoryQuery, InventoryCreate, InventoryPage, InventoryQuery, InventoryUpdate,
    InventoryView, MovementCreate, TransactionView,
)
from backend.services.inventory import change_stock, create_stock, get_stock, history, list_stock


def authorize_inventory(request: Request, user: CurrentUser) -> None:
    if request.method != "GET" and user.role not in (Role.ADMINISTRATOR, Role.PROCUREMENT_MANAGER):
        raise HTTPException(403, "Your role has read-only inventory access.")


StockId = Annotated[int, Path(gt=0, le=MAX_UNITS)]
router = APIRouter(
    prefix="/api/v1/inventory", tags=["Inventory"],
    dependencies=[Depends(check_origin), Depends(authorize_inventory)],
)


@router.get("", response_model=InventoryPage)
def list_inventory(db: Database, query: Annotated[InventoryQuery, Query()]):
    return list_stock(db, query)


@router.post("", response_model=InventoryView, status_code=201)
def add_inventory(db: Database, user: CurrentUser, payload: InventoryCreate):
    return create_stock(db, payload, user.id)


@router.get("/transactions", response_model=Page[TransactionView])
def all_transactions(db: Database, query: Annotated[HistoryQuery, Query()]):
    return history(db, query)


@router.get("/{stock_id}", response_model=InventoryView)
def read_inventory(db: Database, stock_id: StockId):
    return get_stock(db, stock_id)


@router.patch("/{stock_id}", response_model=InventoryView)
def update_inventory(db: Database, user: CurrentUser, stock_id: StockId, payload: InventoryUpdate):
    return change_stock(db, stock_id, user.id, payload.expected_version, payload)


@router.delete("/{stock_id}", status_code=204)
def archive_inventory(db: Database, user: CurrentUser, stock_id: StockId,
                      expected_version: Annotated[int, Query(gt=0, le=MAX_UNITS)]) -> None:
    change_stock(db, stock_id, user.id, expected_version)


@router.get("/{stock_id}/transactions", response_model=Page[TransactionView])
def stock_transactions(db: Database, stock_id: StockId, query: Annotated[HistoryQuery, Query()]):
    return history(db, query, stock_id)


@router.post("/{stock_id}/transactions", response_model=InventoryView, status_code=201)
def record_movement(db: Database, user: CurrentUser, stock_id: StockId, payload: MovementCreate):
    return change_stock(db, stock_id, user.id, payload.expected_version, payload)
