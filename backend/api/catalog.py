from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request

from backend.auth.routes import CurrentUser, Database, check_origin
from backend.models import Product, Role, Supplier, SupplierProduct, SupplierQuotation
from backend.schemas.catalog import (
    ListQuery, MappingCreate, MappingQuery, MappingUpdate, MappingView, Page,
    ProductCreate, ProductUpdate, ProductView, QuotationCreate, QuotationQuery,
    QuotationUpdate, QuotationView, SupplierCreate, SupplierUpdate, SupplierView,
)
from backend.services.catalog import deactivate, get_record, list_records, save_record


def authorize_catalog(request: Request, user: CurrentUser) -> None:
    if request.method != "GET" and user.role not in (Role.ADMINISTRATOR, Role.PROCUREMENT_MANAGER):
        raise HTTPException(403, "Your role has read-only catalog access.")


RecordId = Annotated[int, Path(gt=0, le=2_147_483_647)]
router = APIRouter(
    prefix="/api/v1", tags=["Catalog"],
    dependencies=[Depends(check_origin), Depends(authorize_catalog)],
)


@router.get("/suppliers", response_model=Page[SupplierView])
def list_suppliers(db: Database, query: Annotated[ListQuery, Query()]):
    return list_records(db, Supplier, query)


@router.get("/suppliers/{record_id}", response_model=SupplierView)
def get_supplier(db: Database, record_id: RecordId):
    return get_record(db, Supplier, record_id)


@router.post("/suppliers", response_model=SupplierView, status_code=201)
def create_supplier(db: Database, payload: SupplierCreate):
    return save_record(db, Supplier, payload)


@router.patch("/suppliers/{record_id}", response_model=SupplierView)
def update_supplier(db: Database, record_id: RecordId, payload: SupplierUpdate):
    return save_record(db, Supplier, payload, record_id)


@router.delete("/suppliers/{record_id}", status_code=204)
def deactivate_supplier(db: Database, record_id: RecordId) -> None:
    deactivate(db, Supplier, record_id)


@router.get("/products", response_model=Page[ProductView])
def list_products(db: Database, query: Annotated[ListQuery, Query()]):
    return list_records(db, Product, query)


@router.get("/products/{record_id}", response_model=ProductView)
def get_product(db: Database, record_id: RecordId):
    return get_record(db, Product, record_id)


@router.post("/products", response_model=ProductView, status_code=201)
def create_product(db: Database, payload: ProductCreate):
    return save_record(db, Product, payload)


@router.patch("/products/{record_id}", response_model=ProductView)
def update_product(db: Database, record_id: RecordId, payload: ProductUpdate):
    return save_record(db, Product, payload, record_id)


@router.delete("/products/{record_id}", status_code=204)
def deactivate_product(db: Database, record_id: RecordId) -> None:
    deactivate(db, Product, record_id)


@router.get("/supplier-products", response_model=Page[MappingView])
def list_mappings(db: Database, query: Annotated[MappingQuery, Query()]):
    return list_records(db, SupplierProduct, query)


@router.get("/supplier-products/{record_id}", response_model=MappingView)
def get_mapping(db: Database, record_id: RecordId):
    return get_record(db, SupplierProduct, record_id)


@router.post("/supplier-products", response_model=MappingView, status_code=201)
def create_mapping(db: Database, payload: MappingCreate):
    return save_record(db, SupplierProduct, payload)


@router.patch("/supplier-products/{record_id}", response_model=MappingView)
def update_mapping(db: Database, record_id: RecordId, payload: MappingUpdate):
    return save_record(db, SupplierProduct, payload, record_id)


@router.delete("/supplier-products/{record_id}", status_code=204)
def deactivate_mapping(db: Database, record_id: RecordId) -> None:
    deactivate(db, SupplierProduct, record_id)


@router.get("/quotations", response_model=Page[QuotationView])
def list_quotations(db: Database, query: Annotated[QuotationQuery, Query()]):
    return list_records(db, SupplierQuotation, query)


@router.get("/quotations/{record_id}", response_model=QuotationView)
def get_quotation(db: Database, record_id: RecordId):
    return get_record(db, SupplierQuotation, record_id)


@router.post("/quotations", response_model=QuotationView, status_code=201)
def create_quotation(db: Database, payload: QuotationCreate):
    return save_record(db, SupplierQuotation, payload)


@router.patch("/quotations/{record_id}", response_model=QuotationView)
def update_quotation(db: Database, record_id: RecordId, payload: QuotationUpdate):
    return save_record(db, SupplierQuotation, payload, record_id)


@router.delete("/quotations/{record_id}", status_code=204)
def deactivate_quotation(db: Database, record_id: RecordId) -> None:
    deactivate(db, SupplierQuotation, record_id)
