from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request

from backend.auth.routes import CurrentUser, Database, SessionInfo, check_origin
from backend.models import Role
from backend.schemas.orders import ItemCreate, ItemEdit, OrderCreate, OrderEdit, OrderQuery, ReceiptInput, Transition
from backend.services import order_review, orders


Identifier = Annotated[int, Path(gt=0, le=2_147_483_647)]
Version = Annotated[int, Query(gt=0, le=2_147_483_647)]
router = APIRouter(prefix="/api/v1/orders", tags=["Orders"], dependencies=[Depends(check_origin)])


def authorize_orders(method_user: CurrentUser):
    if method_user.role not in (Role.ADMINISTRATOR, Role.PROCUREMENT_MANAGER):
        orders.fail("Your role has read-only order access.", 403)
    return method_user


Writer = Annotated[SessionInfo, Depends(authorize_orders)]


@router.get("")
def index(db: Database, user: CurrentUser, query: Annotated[OrderQuery, Query()]):
    return orders.list_orders(db, query)


@router.post("", status_code=201)
def create(db: Database, user: Writer, body: OrderCreate):
    return orders.create_order(db, body, user.id)


@router.get("/{order_id}")
def read(db: Database, user: CurrentUser, order_id: Identifier):
    return orders.details(db, order_id)


@router.post("/{order_id}/review")
def review(request: Request, db: Database, user: Writer, order_id: Identifier, expected_version: Version):
    return order_review.review(db, order_id, expected_version, request.app.state.settings)


@router.patch("/{order_id}")
def edit(db: Database, user: Writer, order_id: Identifier, body: OrderEdit):
    return orders.edit_order(db, order_id, body)


@router.delete("/{order_id}", status_code=204)
def archive(db: Database, user: Writer, order_id: Identifier, expected_version: Version):
    orders.archive(db, order_id, expected_version, user.id)


@router.get("/{order_id}/items")
def items(db: Database, user: CurrentUser, order_id: Identifier):
    return [orders.line_view(line) for line in orders.read(db, order_id).items]


@router.post("/{order_id}/items", status_code=201)
def create_item(db: Database, user: Writer, order_id: Identifier, body: ItemCreate):
    return orders.edit_line(db, order_id, body.expected_version, payload=body)


@router.get("/{order_id}/items/{item_id}")
def read_item(db: Database, user: CurrentUser, order_id: Identifier, item_id: Identifier):
    return orders.line_view(orders.find_line(orders.read(db, order_id), item_id))


@router.patch("/{order_id}/items/{item_id}")
def edit_item(db: Database, user: Writer, order_id: Identifier, item_id: Identifier, body: ItemEdit):
    return orders.edit_line(db, order_id, body.expected_version, item_id, body)


@router.delete("/{order_id}/items/{item_id}", status_code=204)
def delete_item(db: Database, user: Writer, order_id: Identifier, item_id: Identifier, expected_version: Version):
    orders.edit_line(db, order_id, expected_version, item_id)


@router.post("/{order_id}/status")
def status(db: Database, user: Writer, order_id: Identifier, body: Transition):
    return orders.transition(db, order_id, body, user.id)


@router.get("/{order_id}/receipts")
def receipts(db: Database, user: CurrentUser, order_id: Identifier):
    return orders.details(db, order_id)["receipts"]


@router.post("/{order_id}/receipts", status_code=201)
def receive(db: Database, user: Writer, order_id: Identifier, body: ReceiptInput):
    return orders.receive(db, order_id, body, user.id)
