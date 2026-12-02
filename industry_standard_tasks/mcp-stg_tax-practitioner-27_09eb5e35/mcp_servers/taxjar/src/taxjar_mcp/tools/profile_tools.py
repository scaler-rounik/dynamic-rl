"""Business Profile + Notification Preferences (Account → Business profile / Notifications).

The Business Profile screen is ONE form: "Save Information" sends every field (email, names,
business name, federal tax id, the whole ship-from address and the whole billing address) in a
single ``PATCH /api/account/profile``. Each write tool here therefore reads the current
profile, overlays the fields the caller changed, and submits the full form exactly as the
browser would (form-level trim on every field, blank street lines sent as null, the
State/Province value dropped when the country is not US/CA).
"""

from __future__ import annotations

from typing import Any, Optional

from mcp.server.fastmcp import FastMCP

from taxjar_mcp import client
from taxjar_mcp.client import BackendError
from taxjar_mcp.tools._common import clean_text, fail, read_only, write
from taxjar_mcp.tools._constants import (
    COUNTRY_OPTIONS,
    NAME_MAX,
    PROFILE_STATE_OPTIONS,
    STATE_ENABLED_COUNTRIES,
)

PROFILE_PATH = "/api/account/profile"
NOTIFICATIONS_PATH = "/api/account/notifications"

_COUNTRY_BY_LABEL = {label.lower(): code for code, label in COUNTRY_OPTIONS.items()}
_STATE_BY_LABEL = {label.lower(): code for code, label in PROFILE_STATE_OPTIONS.items()}


# --------------------------------------------------------------------------- form model


def _form_address(stored: Optional[dict[str, Any]]) -> dict[str, Any]:
    """What an untouched address block submits, given the stored address."""
    stored = stored or {}
    stored_country = (stored.get("country") or "US").strip()
    # An unknown stored country leaves the <select> on its first option ("US"); the State
    # dropdown's disabled state still follows the stored value.
    country = stored_country if stored_country in COUNTRY_OPTIONS else "US"
    state = (stored.get("state") or "").strip()
    if stored_country not in STATE_ENABLED_COUNTRIES or state not in PROFILE_STATE_OPTIONS:
        state = ""
    return {
        "street1": (stored.get("street1") or "").strip() or None,
        "street2": (stored.get("street2") or "").strip() or None,
        "city": (stored.get("city") or "").strip(),
        "state": state,
        "zip": (stored.get("zip") or "").strip(),
        "country": country,
    }


def _resolve_country(value: str, arg: str) -> str:
    text = value.strip()
    if text.upper() in COUNTRY_OPTIONS:
        return text.upper()
    code = _COUNTRY_BY_LABEL.get(text.lower())
    if code:
        return code
    fail(
        f"{arg}: '{value}' is not in the Country dropdown. Allowed values: "
        + ", ".join(f"{code} ({label})" for code, label in COUNTRY_OPTIONS.items())
        + "."
    )


def _resolve_profile_state(value: str, arg: str) -> str:
    text = value.strip()
    if text == "":
        return ""
    if text.upper() in PROFILE_STATE_OPTIONS:
        return text.upper()
    code = _STATE_BY_LABEL.get(text.lower())
    if code:
        return code
    fail(
        f"{arg}: '{value}' is not in the State/Province dropdown. Use a US state / DC / PR "
        "code (e.g. 'WA'), a Canadian province code (AB, BC, MB, NB, NL, NS, NT, NU, ON, PE, "
        "QC, SK, or 'YTA' for Yukon), its full name, or '' for none."
    )


def _edit_address(
    base: dict[str, Any],
    *,
    street1: Optional[str],
    street2: Optional[str],
    city: Optional[str],
    country: Optional[str],
    state: Optional[str],
    zip_code: Optional[str],
) -> tuple[dict[str, Any], list[str]]:
    """Overlay the caller's edits on an address block; returns (block, notes)."""
    block = dict(base)
    notes: list[str] = []
    if street1 is not None:
        block["street1"] = clean_text(street1, "street1") or None
    if street2 is not None:
        block["street2"] = clean_text(street2, "street2") or None
    if city is not None:
        block["city"] = clean_text(city, "city")
    if zip_code is not None:
        block["zip"] = clean_text(zip_code, "zip_code")
    if country is not None:
        block["country"] = _resolve_country(country, "country")
    state_enabled = block["country"] in STATE_ENABLED_COUNTRIES
    if state is not None:
        resolved = _resolve_profile_state(state, "state")
        if resolved and not state_enabled:
            fail(
                "state: the State/Province dropdown is disabled for country "
                f"{block['country']} (it is only enabled for US and CA). Pass state='' or omit it."
            )
        block["state"] = resolved
    elif not state_enabled and block["state"]:
        notes.append(
            f"State/Province '{block['state']}' was cleared because the dropdown is disabled "
            f"for country {block['country']}."
        )
        block["state"] = ""
    return block, notes


def _form_payload(
    profile: dict[str, Any], *, shipping: dict[str, Any], billing: dict[str, Any]
) -> dict[str, Any]:
    """The full Business Profile form body built from the stored profile."""
    return {
        "email": (profile.get("email") or "").strip(),
        "first_name": (profile.get("first_name") or "").strip(),
        "last_name": (profile.get("last_name") or "").strip(),
        "business_name": (profile.get("business_name") or "").strip(),
        "federal_tax_id": (profile.get("federal_tax_id") or "").strip() or None,
        "shipping_address": shipping,
        "billing_address": billing,
    }


def _stored_view(address: Optional[dict[str, Any]]) -> dict[str, Any]:
    """Normalise an address from a response for comparison with a submitted block."""
    address = address or {}
    return {
        "street1": address.get("street1") or None,
        "street2": address.get("street2") or None,
        "city": address.get("city") or "",
        "state": address.get("state") or "",
        "zip": address.get("zip") or "",
        "country": address.get("country") or "",
    }


def _save_profile(payload: dict[str, Any], *, shipping_edited: bool = False) -> dict[str, Any]:
    """Submit the form; explain the over-long-name 500 and the ship-from postal 422."""
    try:
        return client.patch(PROFILE_PATH, payload)
    except BackendError as exc:
        if exc.status == 422 and "ship from address" in exc.detail and not shipping_edited:
            ship = payload["shipping_address"]
            fail(
                f"{exc.detail}. Nothing was saved. The form always re-submits the Default "
                f"Shipping Address, and its current zip '{ship.get('zip')}' does not match the "
                f"postal format of country {ship.get('country')}. Fix it with "
                "update_ship_from_address, then retry."
            )
        if exc.status >= 500:
            too_long = [
                f"{field} is {len(payload[field])} characters"
                for field in ("first_name", "last_name")
                if len(payload[field]) > NAME_MAX
            ]
            if too_long:
                fail(
                    f"{' and '.join(too_long)}; a first or last name longer than {NAME_MAX} "
                    "characters overflows storage, so the server answered HTTP 500 and nothing "
                    "was saved. Shorten it and try again."
                )
        raise


def _load_profile() -> dict[str, Any]:
    return client.get(PROFILE_PATH)


# --------------------------------------------------------------------------- registration


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("Get Business Profile"))
    def get_business_profile() -> dict[str, Any]:
        """Read the account's Business Profile: the signed-in user's login email and first /
        last name, the legal business name, federal tax id, the default ship-from address and
        the billing address.

        Use this before any update_* profile tool to see the current values.
        """
        return _load_profile()

    @mcp.tool(annotations=write("Update Business Profile", destructive=True))
    def update_business_profile(
        email: Optional[str] = None,
        first_name: Optional[str] = None,
        last_name: Optional[str] = None,
        business_name: Optional[str] = None,
        federal_tax_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Change the signed-in user's login email, first name, last name, the legal business
        name and/or the federal tax id (Account → Business profile → "Save Information").

        Pass only the fields to change; the rest of the form is re-submitted unchanged.
        Every value is trimmed, as the form does.

        - email: required by the form; must look like something@domain.tld or the server
          answers 422 and nothing is saved. It becomes the login on the next sign-in.
        - first_name / last_name: saved verbatim after the trim. A value longer than 124
          characters overflows storage: the server answers HTTP 500 and nothing is saved.
        - business_name: the merchant's legal name used on filings (max 255 characters).
        - federal_tax_id: an EIN 'XX-XXXXXXX' or SSN 'XXX-XX-XXXX' including the dashes;
          anything else is rejected with 422. Pass '' to clear it (stored as NULL).

        Addresses are changed with update_ship_from_address / update_billing_address.
        """
        supplied = {
            "email": email,
            "first_name": first_name,
            "last_name": last_name,
            "business_name": business_name,
            "federal_tax_id": federal_tax_id,
        }
        if all(value is None for value in supplied.values()):
            fail(
                "Nothing to update: pass at least one of email, first_name, last_name, "
                "business_name, federal_tax_id."
            )
        profile = _load_profile()
        payload = _form_payload(
            profile,
            shipping=_form_address(profile.get("shipping_address")),
            billing=_form_address(profile.get("billing_address")),
        )
        if email is not None:
            payload["email"] = clean_text(email, "email")
        # Names go to the server untrimmed in length so its 124-character behaviour applies.
        if first_name is not None:
            payload["first_name"] = first_name.strip()
        if last_name is not None:
            payload["last_name"] = last_name.strip()
        if business_name is not None:
            payload["business_name"] = clean_text(business_name, "business_name")
        if federal_tax_id is not None:
            payload["federal_tax_id"] = clean_text(federal_tax_id, "federal_tax_id") or None
        saved = _save_profile(payload)
        return {
            "updated": sorted(key for key, value in supplied.items() if value is not None),
            "profile": saved,
        }

    @mcp.tool(annotations=write("Update Ship-From Address", destructive=True))
    def update_ship_from_address(
        street1: Optional[str] = None,
        street2: Optional[str] = None,
        city: Optional[str] = None,
        country: Optional[str] = None,
        state: Optional[str] = None,
        zip_code: Optional[str] = None,
        apply_to_billing_address: bool = False,
    ) -> dict[str, Any]:
        """Update the Default Shipping (ship-from) address TaxJar uses when an order has no
        ship_from (Account → Business profile → "Default Shipping Address").

        Pass only the sub-fields to change; the six sub-fields are always written together to
        the address the profile's default ship-from points at (no new row is created).

        - street1 / street2 / city: free text, trimmed, max 255 characters ('' clears a line).
        - country: a value from the Country dropdown — US, CA, AU, AT, BE, BG, HR, CY, CZ, DK,
          EE, FI, FR, DE, EL (Greece), HK, HU, IE, IT, LV, LT, LU, MT, NL, NZ, NO, PL, PT, RO,
          SK, SI, ES, SE, CH, AE, UK — or its English name.
        - state: State/Province dropdown value (US state, DC, PR or Canadian province code or
          name). Only enabled for US and CA: for any other country it is cleared, and passing
          a non-empty state is an error.
        - zip_code: must match the country's postal format or the server answers 422 and
          nothing is saved (US: 5 digits or ZIP+4 such as 98225 or 98225-1234; Canada: A1A 1A1).
          A blank zip is accepted.
        - apply_to_billing_address: also write the same six values to the Billing Address in
          the same save (what a user does by typing the address into both sections). This is
          REQUIRED when the account's ship-from and billing address are one shared address
          record: the form submits both blocks and the billing block is applied last, so an
          unchanged billing block overwrites the ship-from edit. In that case this tool
          reports an error and nothing is changed.

        The same stored address record can also be a state's primary nexus address; that
        state's primary address then shows the new values as well — see `nexus_address` in
        get_state_settings.
        """
        edits = (street1, street2, city, country, state, zip_code)
        if all(value is None for value in edits):
            fail(
                "Nothing to update: pass at least one of street1, street2, city, country, "
                "state, zip_code."
            )
        profile = _load_profile()
        shipping, notes = _edit_address(
            _form_address(profile.get("shipping_address")),
            street1=street1,
            street2=street2,
            city=city,
            country=country,
            state=state,
            zip_code=zip_code,
        )
        billing = dict(shipping) if apply_to_billing_address else _form_address(
            profile.get("billing_address")
        )
        saved = _save_profile(
            _form_payload(profile, shipping=shipping, billing=billing), shipping_edited=True
        )
        if _stored_view(saved.get("shipping_address")) != _stored_view(shipping):
            fail(
                "The ship-from address was NOT changed. This account's default ship-from "
                "address and billing address are the same stored address record, and the "
                "Business Profile form applies its Billing Address block last, so the "
                "unchanged billing values overwrote the edit (nothing was modified). Call "
                "update_ship_from_address again with apply_to_billing_address=true to write "
                "the same values to both blocks."
            )
        result: dict[str, Any] = {"profile": saved}
        if notes:
            result["notes"] = notes
        return result

    @mcp.tool(annotations=write("Update Billing Address", destructive=True))
    def update_billing_address(
        street1: Optional[str] = None,
        street2: Optional[str] = None,
        city: Optional[str] = None,
        country: Optional[str] = None,
        state: Optional[str] = None,
        zip_code: Optional[str] = None,
    ) -> dict[str, Any]:
        """Update the Billing Address TaxJar uses on its own invoices (Account → Business
        profile → "Billing Address").

        Pass only the sub-fields to change; the six sub-fields are always written together to
        the address the profile's billing address points at.

        - street1 / street2 / city: free text, trimmed, max 255 characters ('' clears a line).
        - country: a value from the Country dropdown (same list as update_ship_from_address).
        - state: State/Province dropdown value; only enabled for US and CA (cleared otherwise).
        - zip_code: unlike the ship-from address, the billing zip is NOT format-validated by
          the server — any text up to 255 characters is stored as given.

        If the account's billing and ship-from address are one shared address record, the
        ship-from address shows the new values too (the result says so in `notes`) — and a
        billing zip that does not fit the ship-from postal format then makes every later
        profile save fail until update_ship_from_address repairs it. A state whose primary
        nexus address is that same record shows the new values as well.
        """
        edits = (street1, street2, city, country, state, zip_code)
        if all(value is None for value in edits):
            fail(
                "Nothing to update: pass at least one of street1, street2, city, country, "
                "state, zip_code."
            )
        profile = _load_profile()
        shipping = _form_address(profile.get("shipping_address"))
        billing, notes = _edit_address(
            _form_address(profile.get("billing_address")),
            street1=street1,
            street2=street2,
            city=city,
            country=country,
            state=state,
            zip_code=zip_code,
        )
        saved = _save_profile(_form_payload(profile, shipping=shipping, billing=billing))
        if _stored_view(saved.get("billing_address")) != _stored_view(billing):
            fail(
                "The billing address was not saved as requested; the server returned "
                f"{saved.get('billing_address')}."
            )
        if (
            _stored_view(saved.get("shipping_address")) != _stored_view(shipping)
            and _stored_view(saved.get("shipping_address")) == _stored_view(billing)
        ):
            notes.append(
                "The default ship-from address is the same stored address record as the "
                "billing address, so it now shows these values too."
            )
        result: dict[str, Any] = {"profile": saved}
        if notes:
            result["notes"] = notes
        return result

    @mcp.tool(annotations=read_only("Get Notification Preferences"))
    def get_notification_preferences() -> dict[str, Any]:
        """Read the two email notification switches (Account → Notification preferences):
        `due_date_reminders` ("Send me email reminders for my sales tax due dates") and
        `linked_account_disconnect` ("Send me an email when a linked account disconnects
        during import")."""
        return client.get(NOTIFICATIONS_PATH)

    @mcp.tool(annotations=write("Update Notification Preferences", destructive=True))
    def update_notification_preferences(
        due_date_reminders: Optional[bool] = None,
        linked_account_disconnect: Optional[bool] = None,
    ) -> dict[str, Any]:
        """Turn the email notifications on or off (Account → Notification preferences →
        "Update Preferences").

        - due_date_reminders: true/false for "Send me email reminders for my sales tax due
          dates".
        - linked_account_disconnect: true/false for "Send me an email when a linked account
          disconnects during import".

        Pass either or both; a switch you omit keeps its current value (the form always
        submits both checkboxes).
        """
        if due_date_reminders is None and linked_account_disconnect is None:
            fail(
                "Nothing to update: pass due_date_reminders and/or linked_account_disconnect "
                "(true or false)."
            )
        current = client.get(NOTIFICATIONS_PATH)
        payload = {
            "due_date_reminders": (
                bool(current.get("due_date_reminders"))
                if due_date_reminders is None
                else due_date_reminders
            ),
            "linked_account_disconnect": (
                bool(current.get("linked_account_disconnect"))
                if linked_account_disconnect is None
                else linked_account_disconnect
            ),
        }
        return client.patch(NOTIFICATIONS_PATH, payload)
