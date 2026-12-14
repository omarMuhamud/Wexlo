"""Plaid API client (sandbox until M4). Keys come only from the environment."""

import os

import certifi

import plaid.legacy as plaid
from fastapi import HTTPException
from plaid.legacy.api import plaid_api

ENVIRONMENTS = {"sandbox": plaid.Environment.Sandbox}


def plaid_env() -> str:
    return os.getenv("PLAID_ENV", "sandbox").lower()


def get_plaid_client() -> plaid_api.PlaidApi:
    client_id = os.getenv("PLAID_CLIENT_ID")
    secret = os.getenv("PLAID_SECRET")
    if not client_id or not secret:
        raise HTTPException(
            status_code=503,
            detail="Plaid is not configured: set PLAID_CLIENT_ID and PLAID_SECRET in backend/.env",
        )
    env = plaid_env()
    if env not in ENVIRONMENTS:
        # Production needs a human sign-off (M4); refuse anything but sandbox here.
        raise HTTPException(status_code=503, detail=f"PLAID_ENV={env} is not allowed; only sandbox is enabled")
    configuration = plaid.Configuration(
        host=ENVIRONMENTS[env],
        api_key={"clientId": client_id, "secret": secret},
    )
    # Use certifi's CA bundle so TLS verification works even when the local
    # Python has no system certificates (common on macOS installs).
    configuration.ssl_ca_cert = certifi.where()
    return plaid_api.PlaidApi(plaid.ApiClient(configuration))
