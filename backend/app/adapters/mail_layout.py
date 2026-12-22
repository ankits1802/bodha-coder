from __future__ import annotations

import re
from html import escape

from app.core.config import get_settings, site_host

FOOTER_MARK = "--"
ACTION_LINE = re.compile(r"^(?P<lead>.*?)(?P<label>[^.:!?]+):\s*(?P<url>https?://\S+)\s*$")
FONT = "-apple-system, BlinkMacSystemFont, 'SF Pro Text', 'Helvetica Neue', Arial, sans-serif"
PARAGRAPH = '<p style="margin:0 0 16px;font-size:15px;line-height:1.5;color:#1D1D1F">{text}</p>'
BUTTON = (
    '<p style="margin:8px 0 24px"><a href="{url}" style="display:inline-block;background:#3A2470;color:#FFFFFF;'
    'text-decoration:none;font-size:15px;font-weight:600;padding:11px 22px;border-radius:999px">{label}</a></p>'
)
FOOTER = '<p style="margin:0 0 8px;font-size:12.5px;line-height:1.45;color:#6E6E73">{text}</p>'
FOOTER_RULE = '<hr style="border:0;border-top:1px solid #E5E5EA;margin:24px 0 16px">'
PAGE = (
    '<!doctype html><html><body style="margin:0;background:#FAFAF8;font-family:{font}">'
    '<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td align="center" '
    'style="padding:32px 16px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
    'style="max-width:520px;background:#FFFFFF;border-radius:14px"><tr><td style="padding:32px">'
    '<p style="margin:0 0 24px;font-size:13px;font-weight:600;color:#6E6E73">Bodha Assure</p>'
    '<h1 style="margin:0 0 16px;font-size:22px;font-weight:700;color:#1D1D1F">{subject}</h1>{content}'
    "</td></tr></table></td></tr></table></body></html>"
)


def html_from_text(subject: str, body: str) -> str:
    lines = [line.strip() for line in body.splitlines()]
    main, footer = _split_footer(lines)
    blocks = [_block(line) for line in main if line]
    if footer:
        blocks += [FOOTER_RULE, *(FOOTER.format(text=escape(line)) for line in footer if line)]
    return PAGE.format(font=FONT, subject=escape(subject), content="".join(blocks))


def _split_footer(lines: list[str]) -> tuple[list[str], list[str]]:
    if FOOTER_MARK not in lines:
        return lines, []
    mark = lines.index(FOOTER_MARK)
    return lines[:mark], lines[mark + 1 :]


def _block(line: str) -> str:
    action = ACTION_LINE.match(line)
    if action is None or site_host(action.group("url")) not in _own_hosts():
        return PARAGRAPH.format(text=escape(line))
    lead = action.group("lead").strip()
    button = BUTTON.format(url=escape(action.group("url"), quote=True), label=escape(action.group("label").strip()))
    return (PARAGRAPH.format(text=escape(lead)) if lead else "") + button


def _own_hosts() -> set[str]:
    settings = get_settings()
    return {site_host(address) for address in (settings.app_url, settings.admin_url) if address}
