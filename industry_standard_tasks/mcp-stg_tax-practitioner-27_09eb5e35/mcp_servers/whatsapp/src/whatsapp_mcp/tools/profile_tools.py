"""The signed-in account and its business profile."""

from __future__ import annotations

import re
from typing import Any, Literal, Optional

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from whatsapp_mcp import client
from whatsapp_mcp.tools._helpers import compact, ro, rw

_EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
_DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_TIME = re.compile(r"([01]\d|2[0-3]):[0-5]\d")

# The feature catalogue calls the 24-hour mode "open_24_hours"; the app stores "always_open".
_HOURS_ALIASES = {"open_24_hours": "always_open"}


def _me(user: dict[str, Any]) -> dict[str, Any]:
    return compact(
        {
            **{
                k: user.get(k)
                for k in (
                    "id", "jid", "phone_e164", "push_name", "verified_name", "about",
                    "is_business", "is_verified",
                )
            },
            "business_profile": user.get("business_profile"),
        }
    )


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=ro("Get My Profile"))
    async def get_my_profile() -> dict[str, Any]:
        """Read the signed-in business owner's account and business profile.

        Returns the user id and JID (needed to recognise your own messages,
        reactions and votes), display name, About text, and the business
        profile: description, email, websites, address and coverage area
        (`coverage_radius_miles`, null = exact location), categories /
        vertical, hours mode and schedule.
        """
        return _me(await client.get("/v1/users/me"))

    @mcp.tool(annotations=rw("Update Business Profile", destructive=True))
    async def update_business_profile(
        description: Optional[str] = None,
        email: Optional[str] = None,
        websites: Optional[list[str]] = None,
        street: Optional[str] = None,
        city: Optional[str] = None,
        state: Optional[str] = None,
        postal_code: Optional[str] = None,
        country: Optional[str] = None,
        categories: Optional[list[str]] = None,
        vertical: Optional[str] = None,
        coverage_radius_miles: Optional[Literal[0, 1, 5, 10, 20, 30, 50, 100]] = None,
    ) -> dict[str, Any]:
        """Edit the signed-in user's own business profile. Only the arguments you pass change.

        `description` (max 512 characters) and `email` (a valid address; max
        128): pass '' to clear. `websites`: the complete list of website URLs,
        at most 2 — it replaces the existing list. Address: `street` (max
        256), `city`, `state`, `country` (max 80 each), `postal_code` (max
        20). `coverage_radius_miles`: the address's Coverage area, the radius
        served around it — 1 ('< 1 MI'), 5, 10, 20, 30, 50 or 100 ('100+ MI');
        0 sets it back to 'Exact location'. `categories`: up to 3 business
        categories, replacing the current
        ones (the app's picker offers: Other business, Food and drink,
        Shopping & retail, Arts & entertainment, Beauty, cosmetic & personal
        care, Local service, Education, Finance, Hotel, Religious place of
        worship, Travel and transport, Vehicle, aircraft and boat, Other,
        Non-profit organisation, Residence, Not a business). `vertical`: the
        primary category / vertical code (max 40 characters, e.g.
        'PROF_SERVICES'); when you pass `categories` without `vertical`, the
        vertical becomes the first category, as in the app. For business hours
        use update_business_hours.
        """
        body: dict[str, Any] = {}
        if description is not None:
            if len(description) > 512:
                raise ToolError("'description' must be at most 512 characters.")
            body["description"] = description.strip() or None
        if email is not None:
            address = email.strip()
            if address and not _EMAIL.fullmatch(address):
                raise ToolError(f"'email' is not a valid email address (got '{email}').")
            if len(address) > 128:
                raise ToolError("'email' must be at most 128 characters.")
            body["email"] = address or None
        if websites is not None:
            sites = [w.strip() for w in websites if w and w.strip()]
            if len(sites) > 2:
                raise ToolError(f"'websites' allows at most 2 URLs (got {len(sites)}).")
            body["websites"] = sites
        for key, value, limit in (
            ("street", street, 256), ("city", city, 80), ("state", state, 80),
            ("postal_code", postal_code, 20), ("country", country, 80),
        ):
            if value is not None:
                if len(value) > limit:
                    raise ToolError(f"'{key}' must be at most {limit} characters.")
                body[key] = value.strip() or None
        if coverage_radius_miles is not None:
            body["coverage_radius_miles"] = coverage_radius_miles or None
        if categories is not None:
            cats = list(dict.fromkeys(c.strip() for c in categories if c and c.strip()))
            if len(cats) > 3:
                raise ToolError(f"'categories' allows at most 3 entries (got {len(cats)}).")
            body["categories"] = cats
            if vertical is None:
                body["vertical"] = cats[0] if cats else "UNDEFINED"
        if vertical is not None:
            code = vertical.strip()
            if not code:
                raise ToolError("'vertical' must not be empty.")
            if len(code) > 40:
                raise ToolError("'vertical' must be at most 40 characters.")
            body["vertical"] = code
        if not body:
            raise ToolError("Pass at least one business-profile field to change.")
        return _me(await client.patch("/v1/users/me/business-profile", body))

    @mcp.tool(annotations=rw("Update Business Hours", destructive=True))
    async def update_business_hours(
        hours_mode: Literal["always_open", "appointment_only", "custom_hours", "open_24_hours"],
        hours_schedule: Optional[dict[str, list[dict[str, str]]]] = None,
    ) -> dict[str, Any]:
        """Set the signed-in user's own business hours mode (and, optionally, the weekly schedule).

        `hours_mode`: 'always_open' (open 24 hours), 'appointment_only' or
        'custom_hours'. ('open_24_hours' is accepted as another name for
        'always_open', which is the value the app stores.) `hours_schedule` is
        used with 'custom_hours': an object keyed by weekday ('mon' ... 'sun'),
        each a list of {'open': 'HH:MM', 'close': 'HH:MM'} intervals in 24-hour
        time, e.g. {'mon': [{'open': '09:00', 'close': '18:00'}]}. When
        omitted, the saved schedule is kept.
        """
        mode = _HOURS_ALIASES.get(hours_mode, hours_mode)
        body: dict[str, Any] = {"hours_mode": mode}
        if hours_schedule is not None:
            # Without a schedule only the mode is sent: the route keeps the saved schedule as it
            # is (re-sending it would be refused when it was stored in a form the route rejects).
            schedule = hours_schedule
            body["hours_schedule"] = schedule
            for day, intervals in schedule.items():
                if day not in _DAYS:
                    raise ToolError(
                        f"'hours_schedule' has an invalid day '{day}'; use {', '.join(_DAYS)}."
                    )
                for interval in intervals or []:
                    opened, closed = str(interval.get("open", "")), str(interval.get("close", ""))
                    if not _TIME.fullmatch(opened) or not _TIME.fullmatch(closed):
                        raise ToolError(
                            f"'hours_schedule' times for '{day}' must be 'HH:MM' in 24-hour time."
                        )
        user = await client.patch("/v1/users/me/business-profile", body)
        profile = user.get("business_profile") or {}
        return {
            "hours_mode": profile.get("hours_mode"),
            "hours_schedule": profile.get("hours_schedule"),
        }
