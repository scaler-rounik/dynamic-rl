"""Per-state settings (Account → State nexus settings → a state's overview → "Edit" screens).

Each edit screen sends one small ``PATCH /api/account/state_settings/{code}``. The tools
build exactly the body that screen builds and apply the screen's own gating (which rows have
an Edit link, which dropdown options exist, which dates the picker allows), because the
server does not re-check all of it.

Reading follows the screens too. The backend answers one route for the overview page and for
every edit screen, so its response carries more than the overview prints: a change saved for a
later date shows only on its row's edit screen. ``get_state_settings`` therefore returns the
overview by default and one edit screen when asked for it (``edit_screen``), the way the
page's Edit links do. The writing tools keep returning the whole stored record as
``state_settings``: they are the edit screens' own Save buttons.
"""

from __future__ import annotations

from datetime import date
from typing import Any, Literal, Optional

from mcp.server.fastmcp import FastMCP

from taxjar_mcp import client
from taxjar_mcp.client import BackendError
from taxjar_mcp.tools._common import (
    clean_text,
    fail,
    fetch_state_settings,
    iso,
    parse_date,
    read_only,
    require_active_nexus,
    resolve_state_code,
    today,
    write,
)
from taxjar_mcp.tools._constants import FREQUENCY_LABELS, PERIOD_START_MONTHS
from taxjar_mcp.tools.nexus_tools import PaymentSchedule

_MONTH_ABBR = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _path(code: str) -> str:
    return f"/api/account/state_settings/{code}"


def _label(settings: dict[str, Any]) -> str:
    return f"{settings.get('state_name', settings.get('state_code'))} ({settings.get('state_code')})"


def _schedule_choices(settings: dict[str, Any]) -> list[str]:
    """Options the "New payment schedule" dropdown lists for this state right now."""
    excluded = settings.get("scheduled_frequency") or settings.get("payment_schedule")
    return [s for s in settings.get("payment_schedule_options", []) if s != excluded]


def _not_before_today(value: date, arg: str) -> None:
    """The business-name and freight date pickers grey out every day before today."""
    current = today()
    if value < current:
        fail(
            f"{arg}: {iso(value)} is before today ({iso(current)}); this screen's date picker "
            "only allows today or a later date."
        )


_PROFILE_ADDRESS_LABELS = {
    "shipping_address": "default ship-from address",
    "billing_address": "billing address",
}


def _profile_addresses() -> Optional[dict[str, Any]]:
    """The Business Profile's two addresses, or None when the profile cannot be read."""
    try:
        profile = client.get("/api/account/profile")
    except BackendError:
        return None
    return {key: profile.get(key) for key in _PROFILE_ADDRESS_LABELS}


def _period_start_hint(schedule: str) -> str:
    months = PERIOD_START_MONTHS.get(schedule, [])
    if len(months) == 12:
        return "the 1st of any month"
    return "the 1st of " + "/".join(_MONTH_ABBR[m - 1] for m in months)


# ----------------------------------------------------------------- the overview and its edit screens

EditScreen = Literal["payment_schedule", "legal_business_name", "shipping_taxability"]

# What the backend sends for the settings screens but the "<State> overview" page does not
# print: it belongs to a row's edit screen, and is returned only when that screen is opened.
EDIT_SCREEN_FIELDS: dict[str, tuple[str, ...]] = {
    "payment_schedule": ("payment_schedule_options", "scheduled_frequency", "scheduled_frequency_on"),
    "legal_business_name": ("scheduled_business_name", "scheduled_business_name_on"),
    "shipping_taxability": ("scheduled_shipping_taxable", "scheduled_shipping_taxable_on"),
}
_NOT_ON_OVERVIEW = frozenset(field for fields in EDIT_SCREEN_FIELDS.values() for field in fields)

_MONTH_NAMES = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]


def _long_date(value: Any) -> str:
    """ISO "2027-01-01" -> "January 1, 2027", as the screens print dates."""
    try:
        parsed = date.fromisoformat(str(value)[:10])
    except ValueError:
        return str(value)
    return f"{_MONTH_NAMES[parsed.month - 1]} {parsed.day}, {parsed.year}"


def _is_collecting(code: str) -> Optional[bool]:
    """Whether the Dashboard groups the state under "States in which you are collecting
    sales tax and filing manually" (that list is exactly the states flagged as collecting).
    None when the Dashboard cannot be read."""
    try:
        dashboard = client.get("/api/dashboard")
    except BackendError:
        return None
    return any(
        tile.get("state_code") == code for tile in dashboard.get("collecting_states") or []
    )


def _edit_links(settings: dict[str, Any]) -> list[str]:
    """The edit screens with more than the overview that this state's overview links to."""
    if settings.get("nexus_removed_on"):
        return []  # a removed state's overview has no Edit links
    links = ["payment_schedule", "legal_business_name"]
    if settings.get("show_sourcing_freight"):
        links.append("shipping_taxability")
    return links


def _overview(settings: dict[str, Any]) -> dict[str, Any]:
    """The "<State> overview" page: every field it prints, and nothing of its edit screens."""
    view = {key: value for key, value in settings.items() if key not in _NOT_ON_OVERVIEW}
    collecting = _is_collecting(str(settings.get("state_code") or ""))
    view["is_collecting"] = collecting
    view["read_only"] = bool(settings.get("nexus_removed_on"))
    view["edit_screens"] = _edit_links(settings)
    if collecting is None:
        view["notes"] = [
            "is_collecting could not be read (the Dashboard did not answer); get_dashboard "
            "shows which list the state's tile is on."
        ]
    return view


def _no_edit_link(settings: dict[str, Any], row: str) -> Optional[str]:
    """Why the overview shows no Edit link for a row (None when it shows one)."""
    if settings.get("nexus_removed_on"):
        return (
            f"The overview has no Edit link for {row}: nexus in this state was removed on "
            f"{settings['nexus_removed_on']}, and a removed state is read-only until "
            "reinstate_nexus. What is stored for this screen is returned as it is."
        )
    return None


def _payment_schedule_screen(settings: dict[str, Any]) -> dict[str, Any]:
    scheduled = settings.get("scheduled_frequency")
    scheduled_on = settings.get("scheduled_frequency_on")
    screen: dict[str, Any] = {
        "screen": "payment_schedule",
        "opened_by": "Payment schedule → Edit",
        "banner": (
            f"A change has already been scheduled for {_long_date(scheduled_on)}. "
            "Please edit or delete your scheduled change."
            if scheduled and scheduled_on
            else None
        ),
        "current_payment_schedule": settings.get("payment_schedule"),
        "payment_schedule_choices": _schedule_choices(settings),
        "payment_schedule_options": settings.get("payment_schedule_options", []),
        "scheduled_frequency": scheduled,
        "scheduled_frequency_on": scheduled_on,
        "delete_scheduled_change_offered": bool(scheduled),
    }
    notes: list[str] = []
    if scheduled:
        notes.append(
            "The screen prints the date of the pending change (in the banner, and as the "
            "pre-filled effective date). The schedule it changes to is the stored "
            "scheduled_frequency: the screen does not print it, and its \"New payment "
            "schedule\" dropdown (payment_schedule_choices) leaves it out. The state keeps "
            "filing on current_payment_schedule until that date."
        )
    missing = _no_edit_link(settings, "Payment schedule")
    if missing:
        notes.append(missing)
    if notes:
        screen["notes"] = notes
    return screen


def _business_name_screen(settings: dict[str, Any]) -> dict[str, Any]:
    screen: dict[str, Any] = {
        "screen": "legal_business_name",
        "opened_by": "Legal business name → Edit",
        "current_legal_business_name": settings.get("business_name"),
        "scheduled_business_name": settings.get("scheduled_business_name"),
        "scheduled_business_name_on": settings.get("scheduled_business_name_on"),
    }
    notes: list[str] = []
    if settings.get("scheduled_business_name"):
        notes.append(
            "A name change is stored for the date above; the current legal business name "
            "stays in use until then. The screen itself opens with empty \"New legal "
            "business name\" and date inputs."
        )
    missing = _no_edit_link(settings, "Legal business name")
    if missing:
        notes.append(missing)
    if notes:
        screen["notes"] = notes
    return screen


def _shipping_taxability_screen(settings: dict[str, Any]) -> dict[str, Any]:
    taxable = bool(settings.get("shipping_taxable"))
    screen: dict[str, Any] = {
        "screen": "shipping_taxability",
        "opened_by": "Shipping & handling taxability → Edit",
        "current_shipping_taxable": taxable,
        # The "New shipping & handling taxability" dropdown offers only the opposite value.
        "new_taxability_choices": ["exempt"] if taxable else ["taxable"],
        "scheduled_shipping_taxable": settings.get("scheduled_shipping_taxable"),
        "scheduled_shipping_taxable_on": settings.get("scheduled_shipping_taxable_on"),
    }
    notes: list[str] = []
    if settings.get("scheduled_shipping_taxable") is not None:
        notes.append(
            "A taxability change is stored for the date above; shipping & handling stays "
            f"{'taxable' if taxable else 'exempt'} until then. The screen itself opens with "
            "an empty dropdown and date."
        )
    missing = _no_edit_link(settings, "Shipping & handling taxability")
    if missing is None and not settings.get("show_sourcing_freight"):
        missing = (
            f"The overview of {_label(settings)} has no Shipping & handling taxability row "
            "(it is shown only for states that let merchants choose their sourcing), so "
            "there is no Edit link to this screen. What is stored for it is returned as it is."
        )
    if missing:
        notes.append(missing)
    if notes:
        screen["notes"] = notes
    return screen


_EDIT_SCREENS = {
    "payment_schedule": _payment_schedule_screen,
    "legal_business_name": _business_name_screen,
    "shipping_taxability": _shipping_taxability_screen,
}


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("Get State Settings"))
    def get_state_settings(state: str, edit_screen: Optional[EditScreen] = None) -> dict[str, Any]:
        """Read one nexus state's settings: the "<State> overview" page that the wrench icon
        beside the filing frequency on a Dashboard tile opens (the state's name under Account
        → State nexus settings and the Sales Tax Report's "(change)" link open it too).

        Without `edit_screen` the result is that overview page and nothing behind it:
        - Registration information: `payment_schedule`, legal `business_name`,
          `nexus_established` (null = "Nexus not established yet"), `license_type` with
          `license_effective_on`, `state_tax_id`.
        - Advanced calculation settings: `api_enabled` — the row "Calculate tax with TaxJar's
          API" (Enabled / Disabled), which is NOT whether sales tax is collected in the state
          — `tax_source`, `shipping_taxable`. `api_editable` false = that row has no Edit
          link (API calculations are locked for an origin-based state);
          `show_sourcing_freight` false = the page has no Tax sourcing and Shipping &
          handling taxability rows.
        - Locations: the primary `nexus_address` (null = "No location in <state>").
        - AutoFile: `autofile_status` (`active` or `pending`; null = not enrolled),
          `autofile_enrolled_on`, `cost_per_filing`.
        - Removal: `nexus_removed_on`, `nexus_removal_reason`; `read_only` is true once nexus
          was removed (the page then has no Edit links). `default_freight_taxability` is
          the state's own default for shipping & handling, not a setting of the account.
        - `is_collecting`: whether sales tax is being collected in the state — true when its
          Dashboard tile is under "States in which you are collecting sales tax and filing
          manually". The overview page itself does not print this; it is the Dashboard's
          grouping (get_dashboard), repeated here so it is not confused with `api_enabled`.

        Each row of the overview has an Edit link, and what an edit screen shows is not part
        of the overview. A change that was saved for a later date leaves the overview's
        values as they are until that date, so the overview does not tell whether one is
        pending. `edit_screens` names the screens this state's overview links to that hold
        more than the overview; pass one as `edit_screen` to open it:
        - `payment_schedule` (Payment schedule → Edit): the banner "A change has already
          been scheduled for <date>." when a payment schedule change is pending, with the
          stored `scheduled_frequency` + `scheduled_frequency_on`; the schedules the state
          supports (`payment_schedule_options`) and what the "New payment schedule" dropdown
          lists (`payment_schedule_choices`).
        - `legal_business_name` (Legal business name → Edit): a name change saved for a
          later date (`scheduled_business_name` + `scheduled_business_name_on`).
        - `shipping_taxability` (Shipping & handling taxability → Edit): a taxability change
          saved for a later date (`scheduled_shipping_taxable` +
          `scheduled_shipping_taxable_on`).
        The screen comes back as `edit_screen`, after the overview.

        - state: two-letter code or full name of a state on the account (list_nexus_states).
        - edit_screen: omit for the overview alone; `payment_schedule`,
          `legal_business_name` or `shipping_taxability` also opens that row's edit screen.
        """
        settings = fetch_state_settings(resolve_state_code(state))
        result = _overview(settings)
        if edit_screen is not None:
            result["edit_screen"] = _EDIT_SCREENS[edit_screen](settings)
        return result

    @mcp.tool(annotations=write("Update State Payment Schedule", destructive=True))
    def update_state_payment_schedule(
        state: str, payment_schedule: PaymentSchedule, effective_date: str
    ) -> dict[str, Any]:
        """Change a state's payment schedule / filing frequency (state overview → Payment
        schedule → Edit → "Save changes").

        - payment_schedule: one of annually, monthly, quarterly, quarterly_prepay,
          semi_annual, fiscal_annual, bimonthly. It must be one the state supports and not
          the one already in use — or, when a change is already scheduled, not that scheduled
          one unless you are only moving its date. This screen is what
          get_state_settings(state, edit_screen="payment_schedule") reads: its
          `payment_schedule_options` are the schedules the state supports and its
          `payment_schedule_choices` what the dropdown lists now.
        - effective_date: required (YYYY-MM-DD or MM/DD/YYYY). The server snaps it to the
          start of the new schedule's period that contains it:
            * a date in the current open period (or earlier) applies IMMEDIATELY — the state's
              filing_frequency changes now and any pending scheduled change is cleared;
            * a future period start is SCHEDULED — scheduled_frequency and
              scheduled_frequency_on are stored and the current schedule stays in force;
            * a date on or after today that is not itself a period start is a "mixed
              schedule" and is rejected with 422.
          For this rule the server compares against its real system clock, which can be later
          than the app's frozen date reported by get_app_status.
          Period starts: monthly = 1st of any month; bimonthly = 1st of Jan/Mar/May/Jul/Sep/Nov;
          quarterly and quarterly_prepay = 1st of Jan/Apr/Jul/Oct; semi_annual = 1st of
          Jan/Jul; annually = Jan 1; fiscal_annual = Jul 1.

        The result's `outcome` says whether the change was `applied_immediately` or `scheduled`.
        """
        code = resolve_state_code(state)
        before = fetch_state_settings(code)
        require_active_nexus(before, "change the payment schedule")
        effective = parse_date(effective_date, "effective_date")
        options = before.get("payment_schedule_options", [])
        scheduled = before.get("scheduled_frequency")
        current = before.get("payment_schedule")
        if scheduled and payment_schedule == scheduled:
            if iso(effective) == before.get("scheduled_frequency_on"):
                fail(
                    f"{_label(before)} already has a change to '{scheduled}' scheduled for "
                    f"{before.get('scheduled_frequency_on')}; nothing to save. Pass a different "
                    "schedule or date, or use delete_scheduled_payment_schedule_change."
                )
        elif not scheduled and payment_schedule == current:
            fail(
                f"payment_schedule: {_label(before)} already files '{current}'. The dropdown "
                f"offers: {', '.join(_schedule_choices(before)) or '(nothing else)'}."
            )
        elif payment_schedule not in options:
            fail(
                f"payment_schedule: '{payment_schedule}' is not a schedule {_label(before)} "
                f"supports. The dropdown offers: {', '.join(_schedule_choices(before))}."
            )
        try:
            after = client.patch(
                _path(code),
                {
                    "payment_schedule": payment_schedule,
                    "payment_schedule_effective_on": iso(effective),
                },
            )
        except BackendError as exc:
            if exc.status == 422 and "not valid for the current payment schedule" in exc.detail:
                fail(
                    f"effective_date: {exc.detail} {iso(effective)} is on or after today but is "
                    f"not the start of a '{payment_schedule}' period (mixed payment schedule). "
                    f"Use {_period_start_hint(payment_schedule)}, or a past date to apply the "
                    "change immediately."
                )
            raise
        if after.get("scheduled_frequency") == payment_schedule:
            outcome = "scheduled"
            detail = (
                f"'{FREQUENCY_LABELS[payment_schedule]}' is scheduled to start on "
                f"{after.get('scheduled_frequency_on')}; the state keeps filing "
                f"'{after.get('payment_schedule')}' until then."
            )
        else:
            outcome = "applied_immediately"
            detail = (
                f"The state now files '{after.get('payment_schedule')}'; any pending scheduled "
                "change was cleared."
            )
        return {"outcome": outcome, "detail": detail, "state_settings": after}

    @mcp.tool(annotations=write("Delete Scheduled Payment Schedule Change", destructive=True))
    def delete_scheduled_payment_schedule_change(state: str) -> dict[str, Any]:
        """Cancel a state's pending (future-dated) payment schedule change without applying
        it (Payment schedule → Edit → "Delete scheduled change"). Clears scheduled_frequency
        and scheduled_frequency_on; the current payment schedule is untouched.

        Only available while the state has a scheduled change (`scheduled_frequency` in
        get_state_settings(state, edit_screen="payment_schedule")); otherwise this reports
        an error.
        """
        code = resolve_state_code(state)
        before = fetch_state_settings(code)
        require_active_nexus(before, "edit the payment schedule")
        if not before.get("scheduled_frequency"):
            fail(
                f"{_label(before)} has no scheduled payment schedule change to delete; the "
                '"Delete scheduled change" button only appears when one is pending.'
            )
        after = client.patch(_path(code), {"clear_scheduled_frequency": True})
        return {
            "deleted": {
                "scheduled_frequency": before.get("scheduled_frequency"),
                "scheduled_frequency_on": before.get("scheduled_frequency_on"),
            },
            "state_settings": after,
        }

    @mcp.tool(annotations=write("Schedule State Business Name Change", destructive=True))
    def schedule_state_business_name_change(
        state: str, business_name: str, effective_date: str
    ) -> dict[str, Any]:
        """Schedule a new state-level legal business name to take effect on a date (state
        overview → Legal business name → Edit → "Save changes").

        The change is ALWAYS stored as scheduled, never applied on save: it writes
        scheduled_business_name and scheduled_business_name_on, and the state's current
        business_name stays as it is. Read a stored change back with
        get_state_settings(state, edit_screen="legal_business_name").

        - business_name: the new legal business name; required, trimmed, max 255 characters.
        - effective_date: required (YYYY-MM-DD or MM/DD/YYYY); today or later.
        """
        code = resolve_state_code(state)
        before = fetch_state_settings(code)
        require_active_nexus(before, "change the legal business name")
        name = clean_text(business_name, "business_name")
        if not name:
            fail("business_name: the new legal business name is required and cannot be blank.")
        effective = parse_date(effective_date, "effective_date")
        _not_before_today(effective, "effective_date")
        after = client.patch(
            _path(code),
            {"business_name": name, "business_name_effective_on": iso(effective)},
        )
        return {"state_settings": after}

    @mcp.tool(annotations=write("Set Nexus Established Date", destructive=True))
    def set_nexus_established_date(state: str, established_date: str) -> dict[str, Any]:
        """Set — or clear — the date nexus was established in a state (state overview → Nexus
        established → Edit → "Save changes").

        - established_date: the date as YYYY-MM-DD or MM/DD/YYYY (any real calendar date,
          past or future). Pass '' (empty string) to clear it, which is what saving the empty
          field does; the overview then reads "Nexus not established yet" and the License /
          State tax ID screen is blocked until a date is set again.
        """
        code = resolve_state_code(state)
        before = fetch_state_settings(code)
        require_active_nexus(before, "change the nexus established date")
        if established_date.strip() == "":
            payload: dict[str, Any] = {"clear_nexus_established": True}
        else:
            payload = {
                "nexus_established": iso(parse_date(established_date, "established_date"))
            }
        return {"state_settings": client.patch(_path(code), payload)}

    @mcp.tool(annotations=write("Update State License", destructive=True))
    def update_state_license(
        state: str,
        state_tax_id: Optional[str] = None,
        license_effective_date: Optional[str] = None,
    ) -> dict[str, Any]:
        """Set the state tax ID (the state-issued sales-tax permit / registration number)
        and/or the license effective date (state overview → License type or State tax ID →
        Edit → "License details" → "Save changes"). Both live on one screen and are saved
        together.

        - state_tax_id: the permit number; trimmed, max 255 characters, cannot be blank.
        - license_effective_date: YYYY-MM-DD or MM/DD/YYYY.

        Pass either or both; the one you omit keeps its current value (the screen pre-fills
        both). The screen requires BOTH to end up non-empty, so on a state that has no tax id
        or no effective date yet you must supply the missing one too. Saving is blocked while
        the state has no Nexus established date ("You currently do not have a Nexus start
        date set for this state") — set it first with set_nexus_established_date.
        """
        if state_tax_id is None and license_effective_date is None:
            fail("Nothing to update: pass state_tax_id and/or license_effective_date.")
        code = resolve_state_code(state)
        before = fetch_state_settings(code)
        require_active_nexus(before, "change the license")
        if not before.get("nexus_established"):
            fail(
                f"{_label(before)} does not have a Nexus start date set, so the license screen "
                "cannot be saved. Set it with set_nexus_established_date, then retry."
            )
        tax_id = clean_text(
            state_tax_id if state_tax_id is not None else (before.get("state_tax_id") or ""),
            "state_tax_id",
        )
        if not tax_id:
            fail(
                "state_tax_id: the State tax ID is required on this screen and cannot be blank"
                + ("." if state_tax_id is not None else f"; {_label(before)} has none yet, so pass it.")
            )
        if license_effective_date is not None:
            effective = iso(parse_date(license_effective_date, "license_effective_date"))
        else:
            effective = before.get("license_effective_on") or ""
            if not effective:
                fail(
                    "license_effective_date: the License effective date is required on this "
                    f"screen; {_label(before)} has none yet, so pass it."
                )
        after = client.patch(
            _path(code), {"state_tax_id": tax_id, "license_effective_on": effective}
        )
        return {"state_settings": after}

    @mcp.tool(annotations=write("Set State API Calculations", destructive=True))
    def set_state_api_calculations(state: str, enabled: bool) -> dict[str, Any]:
        """Enable or disable TaxJar API sales tax calculations for a state (state overview →
        "Calculate tax with TaxJar's API" → Edit → "Save changes").

        - enabled: true = Enabled, false = Disabled. The screen only offers the opposite of
          the current value; if the state is already in the requested state nothing is sent
          and the result has `changed: false`.

        Not available for origin-based states (e.g. TX, PA, TN — `api_editable` is false in
        get_state_settings): their API calculations are locked and this reports an error.
        """
        code = resolve_state_code(state)
        before = fetch_state_settings(code)
        require_active_nexus(before, "change API calculations")
        if not before.get("api_editable"):
            fail(
                f"API calculations are locked for {_label(before)}: it is an origin-based "
                "state, where the setting has no Edit link and cannot be changed."
            )
        if bool(before.get("api_enabled")) == enabled:
            return {
                "changed": False,
                "detail": f"API calculations are already {'Enabled' if enabled else 'Disabled'}.",
                "state_settings": before,
            }
        after = client.patch(_path(code), {"api_enabled": enabled})
        return {"changed": True, "state_settings": after}

    @mcp.tool(annotations=write("Set State Tax Sourcing", destructive=True))
    def set_state_tax_sourcing(
        state: str, tax_source: Literal["destination", "modified_origin"]
    ) -> dict[str, Any]:
        """Switch a state's tax sourcing method between Destination and Modified Origin
        (state overview → Tax sourcing → Edit → "Save changes"). The primary nexus address
        link, if any, is kept in step with the state.

        - tax_source: `destination` or `modified_origin`. The screen only offers the opposite
          of the current value; if the state already uses the requested method nothing is
          sent and the result has `changed: false`.

        Only "choice sourcing" states have this row (`show_sourcing_freight` true in
        get_state_settings). Pure origin-based states (e.g. TX, PA, TN) are rejected by the
        server with 422.
        """
        code = resolve_state_code(state)
        before = fetch_state_settings(code)
        require_active_nexus(before, "change tax sourcing")
        if before.get("tax_source") == tax_source:
            return {
                "changed": False,
                "detail": f"Tax sourcing is already '{tax_source}'.",
                "state_settings": before,
            }
        try:
            after = client.patch(_path(code), {"tax_source": tax_source})
        except BackendError as exc:
            if exc.status == 422 and not before.get("show_sourcing_freight"):
                fail(
                    f"{exc.detail} {_label(before)} is a pure origin-based state: it has no Tax "
                    "sourcing setting to change."
                )
            raise
        return {"changed": True, "state_settings": after}

    @mcp.tool(annotations=write("Schedule Shipping Taxability Change", destructive=True))
    def schedule_shipping_taxability_change(
        state: str, taxable: bool, effective_date: str
    ) -> dict[str, Any]:
        """Schedule a change to a state's shipping & handling (freight) taxability (state
        overview → Shipping & handling taxability → Edit → "Save changes").

        The change is ALWAYS stored as scheduled: it writes scheduled_shipping_taxable and
        scheduled_shipping_taxable_on; the live shipping_taxable value is not changed. Read a
        stored change back with get_state_settings(state, edit_screen="shipping_taxability").

        - taxable: true = Taxable, false = Exempt. The dropdown only offers the opposite of
          the state's current shipping_taxable value, so requesting the current value is an
          error.
        - effective_date: required (YYYY-MM-DD or MM/DD/YYYY); today or later.

        Only states with `show_sourcing_freight` true (get_state_settings) have this setting;
        origin-based states such as TX, PA or TN do not.
        """
        code = resolve_state_code(state)
        before = fetch_state_settings(code)
        require_active_nexus(before, "change shipping & handling taxability")
        if not before.get("show_sourcing_freight"):
            fail(
                f"{_label(before)} has no Shipping & handling taxability setting: the row is "
                "only shown for states that let merchants choose their sourcing, not for "
                "origin-based states."
            )
        if bool(before.get("shipping_taxable")) == taxable:
            fail(
                f"taxable: shipping & handling is already "
                f"{'Taxable' if taxable else 'Exempt'} in {_label(before)}; the dropdown only "
                f"offers {'Exempt' if taxable else 'Taxable'} (taxable={str(not taxable).lower()})."
            )
        effective = parse_date(effective_date, "effective_date")
        _not_before_today(effective, "effective_date")
        after = client.patch(
            _path(code),
            {"shipping_taxable": taxable, "shipping_taxable_effective_on": iso(effective)},
        )
        return {"state_settings": after}

    @mcp.tool(annotations=write("Set State Primary Nexus Address", destructive=True))
    def set_state_primary_nexus_address(
        state: str,
        location: Literal["single", "multiple", "none"] = "single",
        street1: Optional[str] = None,
        city: Optional[str] = None,
        zip_code: Optional[str] = None,
        street2: Optional[str] = None,
    ) -> dict[str, Any]:
        """Add or update the primary business-location address a merchant has in a state
        (state overview → Locations → Primary address → Edit → "Save changes"). It is the
        fallback ship-from when an order has none.

        - location: the screen's radio — `single` ("Yes - single location"), `multiple`
          ("Yes - multiple locations"; only the primary location is stored) or `none` ("No").
          `none` saves nothing: no address is created and an existing one is NOT removed.
        - street1 (Street address), city, zip_code: required for `single` / `multiple`;
          trimmed, max 255 characters each.
        - street2 (Street address line 2): optional.

        The address's state is always the state being edited (US). If the state has no
        primary address a new address is created and linked as primary, mirroring the
        state's tax sourcing; otherwise the existing primary address is updated in place.
        An existing primary address can be the same stored record as the Business Profile's
        default ship-from / billing address (it is for the account's home state in the
        shipped data); updating it then changes those too, and the result says so in `notes`.
        """
        code = resolve_state_code(state)
        before = fetch_state_settings(code)
        require_active_nexus(before, "change the primary address")
        if location == "none":
            after = client.patch(_path(code), {"nexus_address": None})
            return {
                "changed": False,
                "detail": "'No' selected: nothing was saved and any existing primary address was kept.",
                "state_settings": after,
            }
        fields = {
            "street1": clean_text(street1 or "", "street1"),
            "city": clean_text(city or "", "city"),
            "zip_code": clean_text(zip_code or "", "zip_code"),
        }
        missing = [name for name, value in fields.items() if not value]
        if missing:
            fail(
                f"{', '.join(missing)}: required when location is '{location}' — the screen "
                "needs Street address, City and Zip code."
            )
        line2 = clean_text(street2 or "", "street2") or None
        # An existing primary address is updated in place. That stored address can also be
        # the Business Profile's ship-from / billing address, which then changes with it.
        profile_before = _profile_addresses() if before.get("nexus_address") else None
        after = client.patch(
            _path(code),
            {
                "nexus_address": {
                    "street1": fields["street1"],
                    "street2": line2,
                    "city": fields["city"],
                    "state": code,
                    "zip": fields["zip_code"],
                }
            },
        )
        result: dict[str, Any] = {
            "changed": True,
            "action": "updated" if before.get("nexus_address") else "created",
            "state_settings": after,
        }
        if profile_before is not None:
            profile_after = _profile_addresses()
            touched = [
                label
                for key, label in _PROFILE_ADDRESS_LABELS.items()
                if profile_after is not None and profile_after.get(key) != profile_before.get(key)
            ]
            if touched:
                result["notes"] = [
                    f"The Business Profile's {' and '.join(touched)} changed to these values "
                    f"too: {'they are' if len(touched) > 1 else 'it is'} the same stored "
                    f"address record as {_label(before)}'s primary nexus address. Check "
                    "get_business_profile if the profile address was meant to stay as it was."
                ]
        return result
