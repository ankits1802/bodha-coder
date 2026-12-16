from __future__ import annotations

import asyncio
from dataclasses import dataclass, field

from app.adapters.mail_headers import MailSender
from app.adapters.message_errors import MessageNotSent


@dataclass
class ScriptedMail:
    sent: list[str] = field(default_factory=list)
    refused: set[str] = field(default_factory=set)
    broken: set[str] = field(default_factory=set)
    held: str | None = None
    holding: asyncio.Event = field(default_factory=asyncio.Event)
    let_go: asyncio.Event = field(default_factory=asyncio.Event)

    async def email(self, to: str, *, subject: str, body: str, sender: MailSender | None = None) -> None:
        if to in self.refused:
            raise MessageNotSent("the email was not sent (Throttling)")
        if to in self.broken:
            raise RuntimeError("the mail adapter broke")
        self.sent.append(to)
        if to == self.held:
            self.holding.set()
            await self.let_go.wait()

    async def sms(self, to: str, *, body: str) -> None:
        raise AssertionError("these mails never go by text")
