import asyncio
import time
import logging
import httpx
from config import (
    SKOROZVON_USERNAME, SKOROZVON_API_KEY,
    SKOROZVON_APP_ID, SKOROZVON_APP_SECRET,
    SKOROZVON_API_BASE, SKOROZVON_OAUTH_URL,
    SUCCESS_GROUP,
)
from models import Call

logger = logging.getLogger(__name__)

_token: str | None = None
_token_expires_at: float = 0.0
_refresh_token: str | None = None


async def _get_token(client: httpx.AsyncClient) -> str:
    global _token, _token_expires_at, _refresh_token

    if _token and time.time() < _token_expires_at - 60:
        return _token

    if _refresh_token:
        try:
            resp = await client.post(SKOROZVON_OAUTH_URL, data={
                "grant_type": "refresh_token",
                "refresh_token": _refresh_token,
                "client_id": SKOROZVON_APP_ID,
                "client_secret": SKOROZVON_APP_SECRET,
            })
            data = resp.json()
            if resp.status_code == 200 and "access_token" in data:
                _token = data["access_token"]
                _refresh_token = data.get("refresh_token", _refresh_token)
                _token_expires_at = time.time() + data.get("expires_in", 7200)
                return _token
        except Exception:
            pass
        _refresh_token = None
        logger.warning("Refresh token invalid, re-authenticating with password grant")

    resp = await client.post(SKOROZVON_OAUTH_URL, data={
        "grant_type": "password",
        "username": SKOROZVON_USERNAME,
        "api_key": SKOROZVON_API_KEY,
        "client_id": SKOROZVON_APP_ID,
        "client_secret": SKOROZVON_APP_SECRET,
    })
    resp.raise_for_status()
    data = resp.json()
    if "access_token" not in data:
        raise RuntimeError(f"OAuth error: {data}")
    _token = data["access_token"]
    _refresh_token = data.get("refresh_token")
    _token_expires_at = time.time() + data.get("expires_in", 7200)
    return _token


def _parse_utc(started_at: dict | str | None) -> str:
    if isinstance(started_at, dict):
        return started_at.get("utc", "") or ""
    return started_at or ""


async def fetch_successful_calls(since_ts: int) -> list[Call]:
    calls: list[Call] = []
    page = 1
    async with httpx.AsyncClient(timeout=20) as client:
        token = await _get_token(client)
        headers = {"Authorization": f"Bearer {token}"}

        while True:
            resp = await client.get(
                f"{SKOROZVON_API_BASE}/calls",
                headers=headers,
                params={
                    "start_time": since_ts,
                    "sort_by_start": "true",
                    "sort_direction": "ASC",
                    "length": 100,
                    "page": page,
                },
            )
            resp.raise_for_status()
            data = resp.json()
            items = data.get("data", [])

            for c in items:
                if c.get("scenario_result_group_title") != SUCCESS_GROUP:
                    continue
                project_id = str(c.get("call_project_id", ""))
                calls.append(Call(
                    id=c["id"],
                    phone=c.get("phone", ""),
                    contact_name=c.get("top_lead_name") or c.get("nested_lead_name") or "—",
                    call_project_id=project_id,
                    call_project_title=c.get("call_project_title", ""),
                    result_name=c.get("scenario_result_group_title"),
                    started_at_utc=_parse_utc(c.get("started_at")),
                    duration_sec=c.get("duration") or 0,
                    recording_url=c.get("recording_url"),
                    # operator_comment is not returned by REST API — only via webhooks.
                    # Will be populated by webhook handler (future feature).
                    operator_comment=None,
                ))

            pagination = data.get("pagination", {})
            if page >= pagination.get("total_pages", 1):
                break
            page += 1

    return calls


async def get_call_recording_url(call_id: int) -> str | None:
    async with httpx.AsyncClient(timeout=20) as client:
        token = await _get_token(client)
        headers = {"Authorization": f"Bearer {token}"}
        resp = await client.get(
            f"{SKOROZVON_API_BASE}/calls/{call_id}",
            headers=headers,
        )
        resp.raise_for_status()
        data = resp.json()
        call = data.get("data", data)
        return call.get("recording_url")


def get_recording_download_url(call_id: int, access_token: str) -> str:
    return f"https://api.skorozvon.ru/api/v2/calls/{call_id}.mp3?access_token={access_token}"


async def fetch_all_projects() -> list[dict]:
    projects = []
    page = 1
    async with httpx.AsyncClient(timeout=30) as client:
        token = await _get_token(client)
        headers = {"Authorization": f"Bearer {token}"}
        while True:
            resp = await client.get(
                f"{SKOROZVON_API_BASE}/call_projects",
                headers=headers,
                params={"length": 100, "page": page},
            )
            resp.raise_for_status()
            data = resp.json()
            projects.extend(data.get("data", []))
            pg = data.get("pagination", {})
            if page >= pg.get("total_pages", 1):
                break
            page += 1
    return projects


async def get_current_token() -> str:
    async with httpx.AsyncClient(timeout=20) as client:
        return await _get_token(client)
