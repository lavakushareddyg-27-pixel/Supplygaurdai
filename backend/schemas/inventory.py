from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from backend.schemas.catalog import FilterId, Input, Page, Quantity


MAX_UNITS = 2_147_483_647
Balance = Annotated[int, Field(strict=True, ge=0, le=MAX_UNITS)]
Warehouse = Annotated[str, StringConstraints(min_length=1, max_length=40, to_upper=True)]
Source = Literal["observed", "simulated"]
Risk = Literal["healthy", "low", "critical", "out", "unassessed", "archived"]
Movement = Literal["receipt", "withdrawal", "adjustment", "reservation", "release"]
Kind = Literal[Movement, "opening", "planning", "archive", "restore"]
Demand = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=4, allow_inf_nan=False)]


class Plan(Input):
    daily_demand: Demand | None = None
    demand_source: Source | None = None
    safety_stock: Balance | None = None
    reorder_level: Balance | None = None


class InventoryCreate(Plan):
    product_id: Quantity
    warehouse_code: Warehouse
    on_hand: Balance = 0
    reserved: Balance = 0


class InventoryUpdate(Plan):
    expected_version: Quantity
    is_active: Literal[True] | None = None

    @model_validator(mode="after")
    def changes(self):
        if not self.model_fields_set - {"expected_version"}:
            raise ValueError("Provide planning changes or restore the record.")
        if "is_active" in self.model_fields_set and self.is_active is not True:
            raise ValueError("Use DELETE to archive a record.")
        return self


class MovementCreate(Input):
    expected_version: Quantity
    kind: Movement
    quantity: int = Field(strict=True, ge=-MAX_UNITS, le=MAX_UNITS)
    note: str | None = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def valid_movement(self):
        if self.quantity == 0 or (self.quantity < 0 and self.kind != "adjustment"):
            raise ValueError("Enter a positive quantity or a nonzero signed adjustment.")
        if self.kind == "adjustment" and not self.note:
            raise ValueError("Explain the stock adjustment.")
        return self


class Search(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    q: str = Field(default="", max_length=160)
    warehouse_code: Warehouse | None = None
    product_id: FilterId | None = None
    page: int = Field(default=1, ge=1, le=10_000_000)
    page_size: int = Field(default=10, ge=1, le=100)


class InventoryQuery(Search):
    risk: Literal["healthy", "low", "critical", "out", "unassessed", "alert"] | None = None
    status: Literal["active", "archived", "all"] = "active"


class HistoryQuery(Search):
    kind: Kind | None = None


class BalanceView(BaseModel):
    product_id: int
    product_name: str
    sku: str
    unit_of_measure: str
    warehouse_code: str
    is_synthetic: bool
    version: int
    on_hand: int
    reserved: int
    available: int
    daily_demand: Decimal | None
    demand_source: Source | None
    safety_stock: int | None
    reorder_level: int | None


class InventoryView(BalanceView):
    id: int
    is_active: bool
    risk: Risk
    low_stock: bool
    coverage_days: Decimal | None
    estimated_stockout: date | None
    updated_at: datetime


class InventorySummary(BaseModel):
    active_records: int
    warehouses: int
    low_stock: int
    out_of_stock: int
    synthetic_records: int
    unassessed: int


class InventoryPage(Page[InventoryView]):
    summary: InventorySummary
    as_of: date


class TransactionView(BalanceView):
    id: int
    inventory_id: int
    actor_id: int | None
    actor_name: str | None
    kind: Kind
    on_hand_delta: int
    reserved_delta: int
    note: str | None
    created_at: datetime
