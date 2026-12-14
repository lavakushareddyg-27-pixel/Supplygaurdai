from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Generic, Literal, TypeVar

from iso4217 import Currency
from pydantic import (
    AfterValidator, BaseModel, ConfigDict, EmailStr, Field, StringConstraints, model_validator,
)


def currency_code(value: str) -> str:
    try:
        currency = Currency(value.upper())
    except ValueError:
        currency = None
    if currency is None or currency.exponent is None:
        raise ValueError("Use a recognized ISO 4217 currency, such as USD or INR.")
    return currency.value


Identifier = Annotated[str, StringConstraints(min_length=1, max_length=60, to_upper=True)]
SupplierCode = Annotated[str, StringConstraints(min_length=1, max_length=40, to_upper=True)]
Name = Annotated[str, Field(min_length=1, max_length=160)]
Unit = Annotated[str, Field(min_length=1, max_length=20)]
Quantity = Annotated[int, Field(strict=True, gt=0, le=2_147_483_647)]
FilterId = Annotated[int, Field(gt=0, le=2_147_483_647)]
LeadTime = Annotated[int, Field(strict=True, ge=0, le=2_147_483_647)]
Price = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=4, allow_inf_nan=False)]
CurrencyCode = Annotated[str, AfterValidator(currency_code)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Changes(Input):
    @model_validator(mode="after")
    def require_changes(self):
        if not self.model_fields_set:
            raise ValueError("Provide at least one change.")
        nullable = {"capacity", "lead_time_days", "contact_email", "valid_until"}
        for field in self.model_fields_set - nullable:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be empty.")
        return self


class SupplierCreate(Input):
    code: SupplierCode
    name: Name
    contact_email: EmailStr | None = None
    capacity: Quantity | None = None


class SupplierUpdate(Changes):
    code: SupplierCode | None = None
    name: Name | None = None
    contact_email: EmailStr | None = None
    capacity: Quantity | None = None


class ProductCreate(Input):
    sku: Identifier
    name: Name
    unit_of_measure: Unit = "each"


class ProductUpdate(Changes):
    sku: Identifier | None = None
    name: Name | None = None
    unit_of_measure: Unit | None = None


class MappingCreate(Input):
    supplier_id: Quantity
    product_id: Quantity
    supplier_sku: Identifier
    capacity: Quantity | None = None
    lead_time_days: LeadTime | None = None


class MappingUpdate(Changes):
    supplier_sku: Identifier | None = None
    capacity: Quantity | None = None
    lead_time_days: LeadTime | None = None


class QuotationCreate(Input):
    supplier_product_id: Quantity
    quote_number: Identifier
    quoted_on: date
    valid_until: date | None = None
    currency: CurrencyCode
    unit_price: Price
    minimum_quantity: Quantity = 1


class QuotationUpdate(Changes):
    quote_number: Identifier | None = None
    quoted_on: date | None = None
    valid_until: date | None = None
    currency: CurrencyCode | None = None
    unit_price: Price | None = None
    minimum_quantity: Quantity | None = None


class ListQuery(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    q: str = Field(default="", max_length=160)
    status: Literal["all", "active", "inactive", "expired"] = "all"
    sort: str = "id"
    direction: Literal["asc", "desc"] = "asc"
    page: int = Field(default=1, ge=1, le=10_000_000)
    page_size: int = Field(default=10, ge=1, le=100)


class MappingQuery(ListQuery):
    supplier_id: FilterId | None = None
    product_id: FilterId | None = None


class QuotationQuery(MappingQuery):
    supplier_product_id: FilterId | None = None
    currency: CurrencyCode | None = None


class Record(BaseModel):
    id: int
    status: Literal["active", "inactive", "expired"]
    is_active: bool
    is_synthetic: bool
    created_at: datetime
    updated_at: datetime


class SupplierView(Record):
    code: str
    name: str
    contact_email: str | None
    capacity: int | None
    product_count: int


class ProductView(Record):
    sku: str
    name: str
    unit_of_measure: str
    available_quantity: int | None
    supplier_count: int


class LinkedView(Record):
    supplier_id: int
    supplier_name: str
    supplier_code: str
    product_id: int
    product_name: str
    product_sku: str
    unit_of_measure: str
    supplier_sku: str
    lead_time_days: int | None
    available_quantity: int | None
    effective_capacity: int | None


class MappingView(LinkedView):
    capacity: int | None


class QuotationView(LinkedView):
    supplier_product_id: int
    quote_number: str
    quoted_on: date
    valid_until: date | None
    unit_price: Decimal
    currency: str
    minimum_quantity: int


T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
