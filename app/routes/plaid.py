# app/routes/plaid.py
import os
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter(tags=["plaid"])

_PLAID_CLIENT_ID = os.getenv("PLAID_CLIENT_ID", "")
_PLAID_SECRET = os.getenv("PLAID_SECRET", "")
_PLAID_ENV = os.getenv("PLAID_ENV", "sandbox")


class PublicTokenExchange(BaseModel):
    public_token: str


@router.get("/create_link_token")
async def create_link_token():
    """Return a Plaid Link token. Falls back to a mock token in sandbox/demo mode."""
    if not _PLAID_CLIENT_ID or not _PLAID_SECRET:
        # Demo mode: return a fake token so the UI still renders
        return {"link_token": "link-sandbox-demo-token", "demo": True}

    try:
        import plaid
        from plaid.api import plaid_api
        from plaid.model.link_token_create_request import LinkTokenCreateRequest
        from plaid.model.link_token_create_request_user import LinkTokenCreateRequestUser
        from plaid.model.products import Products
        from plaid.model.country_code import CountryCode

        env_map = {
            "sandbox": plaid.Environment.Sandbox,
            "development": plaid.Environment.Development,
            "production": plaid.Environment.Production,
        }
        configuration = plaid.Configuration(
            host=env_map.get(_PLAID_ENV, plaid.Environment.Sandbox),
            api_key={"clientId": _PLAID_CLIENT_ID, "secret": _PLAID_SECRET},
        )
        client = plaid_api.PlaidApi(plaid.ApiClient(configuration))
        request = LinkTokenCreateRequest(
            products=[Products("transactions")],
            client_name="FinSight Pro",
            country_codes=[CountryCode("GB")],
            language="en",
            user=LinkTokenCreateRequestUser(client_user_id="demo-user"),
        )
        response = client.link_token_create(request)
        return {"link_token": response["link_token"]}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Plaid error: {exc}")


@router.post("/exchange_public_token")
async def exchange_public_token(payload: PublicTokenExchange):
    """Exchange a Plaid public token for an access token."""
    if not _PLAID_CLIENT_ID or not _PLAID_SECRET:
        return {"access_token": "access-sandbox-demo", "item_id": "item-demo", "demo": True}

    try:
        import plaid
        from plaid.api import plaid_api
        from plaid.model.item_public_token_exchange_request import ItemPublicTokenExchangeRequest

        env_map = {
            "sandbox": plaid.Environment.Sandbox,
            "development": plaid.Environment.Development,
            "production": plaid.Environment.Production,
        }
        configuration = plaid.Configuration(
            host=env_map.get(_PLAID_ENV, plaid.Environment.Sandbox),
            api_key={"clientId": _PLAID_CLIENT_ID, "secret": _PLAID_SECRET},
        )
        client = plaid_api.PlaidApi(plaid.ApiClient(configuration))
        response = client.item_public_token_exchange(
            ItemPublicTokenExchangeRequest(public_token=payload.public_token)
        )
        return {"access_token": response["access_token"], "item_id": response["item_id"]}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Plaid error: {exc}")
