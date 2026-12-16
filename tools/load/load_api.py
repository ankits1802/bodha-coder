from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any

import httpx

__all__ = ["Account", "Answer", "LoadApi", "LoadFailed"]

REQUEST_SECONDS = 180.0
UNAUTHORIZED = 401
ALLOWED_HOSTS = ("127.0.0.1", "localhost")
ERROR_TEXT = 300


class LoadFailed(RuntimeError):
    pass


@dataclass(frozen=True)
class Account:
    email: str
    password: str = field(repr=False)


@dataclass(frozen=True)
class Answer:
    status: int
    seconds: float
    body: Any
    text: str

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300

    def problem(self, what: str) -> str:
        return f"{what} answered {self.status}: {self.text[:ERROR_TEXT]}"


class LoadApi:
    def __init__(self, client: httpx.AsyncClient, host: str, account: Account) -> None:
        self._client = client
        self._host = host
        self._account = account
        self._token: str | None = None
        self._renewing = asyncio.Lock()

    @staticmethod
    def client(base_url: str) -> httpx.AsyncClient:
        refuse_remote(base_url)
        return httpx.AsyncClient(base_url=base_url, timeout=REQUEST_SECONDS)

    async def sign_in(self) -> None:
        body = {"email": self._account.email, "password": self._account.password}
        answer = await self._send("POST", "/api/auth/login", json=body)
        token = answer.body.get("access_token") if answer.ok and isinstance(answer.body, dict) else None
        if not token:
            raise LoadFailed(answer.problem("sign-in") + "; the load account must sign in without two-step")
        self._token = token

    async def call(self, method: str, path: str, **options: Any) -> Answer:
        used = self._token
        answer = await self._send(method, path, **options)
        if answer.status != UNAUTHORIZED:
            return answer
        await self._renew(used)
        return await self._send(method, path, **options)

    async def _renew(self, used: str | None) -> None:
        async with self._renewing:
            if self._token == used:
                await self.sign_in()

    async def _send(self, method: str, path: str, **options: Any) -> Answer:
        headers = {"Host": self._host, "Accept": "application/json"}
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        started = time.perf_counter()
        response = await self._client.request(method, path, headers=headers, **options)
        seconds = time.perf_counter() - started
        body = response.json() if response.headers.get("content-type", "").startswith("application/json") else None
        return Answer(response.status_code, seconds, body, response.text)


def refuse_remote(base_url: str) -> None:
    host = httpx.URL(base_url).host
    if host not in ALLOWED_HOSTS:
        raise LoadFailed(f"refusing to load {host}: this test runs against a local stack only")
