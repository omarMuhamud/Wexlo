"""Plaid sandbox: link a bank, exchange the token, sync accounts + transactions.

Read-only by design: Wexlo only asks Plaid for the `transactions` product
and never initiates transfers or payments.
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app import models
from app.crypto import encrypt
from app.database import get_db
from app.plaid_client import get_plaid_client, plaid_env
from app.plaid_sync import sync_item
from app.security import current_user

router = APIRouter()

# First Platypus Bank: Plaid's non-OAuth sandbox bank with realistic transactions.
SANDBOX_INSTITUTION = "ins_109508"


class ExchangeIn(BaseModel):
    public_token: str
    institution_name: str | None = None


class SyncResult(BaseModel):
    items: int
    accounts: int
    added: int
    modified: int
    removed: int


class ItemStatus(BaseModel):
    id: int
    institution_name: str | None
    last_synced_at: str | None
    accounts: int


def _plaid_error(e: Exception) -> HTTPException:
    body = getattr(e, "body", None) or str(e)
    return HTTPException(status_code=502, detail=f"Plaid error: {body}")


def _link_and_sync(db: Session, client, user_id: int, public_token: str, institution_name: str | None) -> SyncResult:
    from plaid.legacy.model.item_public_token_exchange_request import ItemPublicTokenExchangeRequest

    try:
        resp = client.item_public_token_exchange(ItemPublicTokenExchangeRequest(public_token=public_token))
    except HTTPException:
        raise
    except Exception as e:  # plaid ApiException
        raise _plaid_error(e)
    item = db.query(models.PlaidItem).filter_by(item_id=resp["item_id"]).first()
    if item is not None and item.user_id != user_id:
        raise HTTPException(status_code=409, detail="This bank login is linked to another account")
    if item is None:
        item = models.PlaidItem(user_id=user_id, item_id=resp["item_id"], access_token_encrypted="")
        db.add(item)
    item.access_token_encrypted = encrypt(resp["access_token"])
    item.institution_name = institution_name or item.institution_name
    db.commit()
    try:
        counts = sync_item(db, client, item)
    except Exception as e:
        raise _plaid_error(e)
    return SyncResult(items=1, **counts)


@router.post("/link-token")
def create_link_token(user: models.User = Depends(current_user), client=Depends(get_plaid_client)):
    from plaid.legacy.model.country_code import CountryCode
    from plaid.legacy.model.link_token_create_request import LinkTokenCreateRequest
    from plaid.legacy.model.link_token_create_request_user import LinkTokenCreateRequestUser
    from plaid.legacy.model.products import Products

    req = LinkTokenCreateRequest(
        user=LinkTokenCreateRequestUser(client_user_id=f"wexlo-user-{user.id}"),
        client_name="Wexlo",
        products=[Products("transactions")],
        country_codes=[CountryCode("US")],
        language="en",
    )
    try:
        resp = client.link_token_create(req)
    except Exception as e:
        raise _plaid_error(e)
    return {"link_token": resp["link_token"], "environment": plaid_env()}


@router.post("/exchange", response_model=SyncResult)
def exchange_public_token(
    body: ExchangeIn, db: Session = Depends(get_db), user: models.User = Depends(current_user), client=Depends(get_plaid_client)
):
    return _link_and_sync(db, client, user.id, body.public_token, body.institution_name)


@router.post("/sandbox-link", response_model=SyncResult)
def sandbox_link(db: Session = Depends(get_db), user: models.User = Depends(current_user), client=Depends(get_plaid_client)):
    """Sandbox only: link First Platypus Bank without the Link UI (for testing)."""
    from plaid.legacy.model.products import Products
    from plaid.legacy.model.sandbox_public_token_create_request import SandboxPublicTokenCreateRequest

    if plaid_env() != "sandbox":
        raise HTTPException(status_code=403, detail="sandbox-link only works with PLAID_ENV=sandbox")
    try:
        resp = client.sandbox_public_token_create(
            SandboxPublicTokenCreateRequest(institution_id=SANDBOX_INSTITUTION, initial_products=[Products("transactions")])
        )
    except Exception as e:
        raise _plaid_error(e)
    return _link_and_sync(db, client, user.id, resp["public_token"], "First Platypus")


@router.post("/sync", response_model=SyncResult)
def sync_all(db: Session = Depends(get_db), user: models.User = Depends(current_user), client=Depends(get_plaid_client)):
    items = db.query(models.PlaidItem).filter_by(user_id=user.id).all()
    total = SyncResult(items=len(items), accounts=0, added=0, modified=0, removed=0)
    for item in items:
        try:
            counts = sync_item(db, client, item)
        except Exception as e:
            raise _plaid_error(e)
        total.accounts += counts["accounts"]
        total.added += counts["added"]
        total.modified += counts["modified"]
        total.removed += counts["removed"]
    return total


@router.get("/status", response_model=list[ItemStatus])
def status(db: Session = Depends(get_db), user: models.User = Depends(current_user)):
    """Linked banks for the signed-in user. Works without Plaid keys."""
    user_id = user.id
    items = db.query(models.PlaidItem).filter_by(user_id=user_id).all()
    out = []
    for it in items:
        n = db.query(models.Account).filter(
            models.Account.user_id == user_id, models.Account.plaid_account_id.isnot(None)
        ).count()
        out.append(ItemStatus(id=it.id, institution_name=it.institution_name,
                              last_synced_at=it.last_synced_at.isoformat() if it.last_synced_at else None, accounts=n))
    return out
