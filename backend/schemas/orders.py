from datetime import date
from typing import Literal

from pydantic import Field, model_validator

from backend.schemas.catalog import CurrencyCode, FilterId, Identifier, Input, Price, Quantity
from backend.schemas.inventory import Warehouse
from backend.services.inventory import today


Status = Literal["draft", "confirmed", "shipped", "partially_delivered", "delivered", "cancelled"]


class OrderQuery(Input):
    q: str = Field(default="", max_length=160)
    status: Status | None = None
    supplier_id: FilterId | None = None
    overdue: bool | None = None
    archived: bool = False
    sort: Literal["order_number", "supplier", "ordered_on", "expected_delivery", "status"] = "ordered_on"
    direction: Literal["asc", "desc"] = "desc"
    page: int = Field(default=1, ge=1, le=10_000_000)
    page_size: int = Field(default=10, ge=1, le=100)


class ItemInput(Input):
    product_id: Quantity
    quantity: Quantity
    unit_price: Price
    quotation_id: Quantity | None = None


class ItemCreate(ItemInput):
    expected_version: Quantity


class ItemEdit(Input):
    expected_version: Quantity
    product_id: Quantity | None = None
    quantity: Quantity | None = None
    unit_price: Price | None = None
    quotation_id: Quantity | None = None

    @model_validator(mode="after")
    def check_patch(self):
        if not self.model_fields_set - {"expected_version"}:
            raise ValueError("Provide a line change.")
        if any(getattr(self, field) is None for field in self.model_fields_set - {"quotation_id"}):
            raise ValueError("Only the quotation can be cleared.")
        return self


class OrderFields(Input):
    order_number: Identifier
    supplier_id: Quantity
    currency: CurrencyCode
    ordered_on: date = Field(default_factory=today)
    expected_delivery: date
    warehouse_code: Warehouse


class OrderCreate(OrderFields):
    items: list[ItemInput] = Field(default_factory=list, max_length=100)


class OrderEdit(Input):
    expected_version: Quantity
    order_number: Identifier | None = None
    supplier_id: Quantity | None = None
    currency: CurrencyCode | None = None
    ordered_on: date | None = None
    expected_delivery: date | None = None
    warehouse_code: Warehouse | None = None

    @model_validator(mode="after")
    def check_patch(self):
        fields = self.model_fields_set - {"expected_version"}
        if not fields or any(getattr(self, field) is None for field in fields):
            raise ValueError("Provide at least one nonempty order field.")
        return self


class Transition(Input):
    expected_version: Quantity
    status: Literal["confirmed", "shipped", "cancelled"]


class ReceiptLine(Input):
    item_id: Quantity
    quantity: Quantity


class ReceiptInput(Input):
    expected_version: Quantity
    reference: Identifier
    delivered_on: date
    items: list[ReceiptLine] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def unique_items(self):
        if len({line.item_id for line in self.items}) != len(self.items):
            raise ValueError("Include each line only once per receipt.")
        return self
