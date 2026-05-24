# src/services/fetch_transactions.py
# Fetches real transactions from Plaid sandbox.
# Requires PLAID_CLIENT_ID, PLAID_SECRET, and a valid access token in .env.
import os
import time
from datetime import datetime, timedelta
from dotenv import load_dotenv

load_dotenv()

_CLIENT_ID = os.getenv("PLAID_CLIENT_ID", "")
_SECRET = os.getenv("PLAID_SECRET", "")
_ENV = os.getenv("PLAID_ENV", "sandbox")
_ACCESS_TOKEN = os.getenv("PLAID_ACCESS_TOKEN", "")


def get_plaid_client():
    import plaid
    from plaid.api import plaid_api

    env_map = {
        "sandbox": plaid.Environment.Sandbox,
        "development": plaid.Environment.Development,
        "production": plaid.Environment.Production,
    }
    configuration = plaid.Configuration(
        host=env_map.get(_ENV, plaid.Environment.Sandbox),
        api_key={"clientId": _CLIENT_ID, "secret": _SECRET},
    )
    return plaid_api.PlaidApi(plaid.ApiClient(configuration))


def get_access_token(public_token: str) -> str:
    from plaid.model.item_public_token_exchange_request import ItemPublicTokenExchangeRequest
    client = get_plaid_client()
    response = client.item_public_token_exchange(
        ItemPublicTokenExchangeRequest(public_token=public_token)
    )
    return response["access_token"]


def fetch_transactions(days: int = 30, count: int = 100) -> list[dict]:
    """Fetch transactions from Plaid for the last N days."""
    from plaid.model.transactions_get_request import TransactionsGetRequest
    from plaid.model.transactions_get_request_options import TransactionsGetRequestOptions

    if not _ACCESS_TOKEN:
        raise RuntimeError("PLAID_ACCESS_TOKEN not set in .env")

    # Plaid sandbox needs a short delay after account linking
    time.sleep(2)

    client = get_plaid_client()
    end_date = datetime.now().date()
    start_date = (datetime.now() - timedelta(days=days)).date()

    request = TransactionsGetRequest(
        access_token=_ACCESS_TOKEN,
        start_date=start_date,
        end_date=end_date,
        options=TransactionsGetRequestOptions(count=count),
    )
    response = client.transactions_get(request)
    return [
        {
            "date": str(tx["date"]),
            "amount": float(tx["amount"]),
            "name": tx.get("name", ""),
            "merchant": tx.get("merchant_name", ""),
        }
        for tx in response["transactions"]
    ]
