"""State nexus lifecycle (Account → State nexus settings): list, add, remove, reinstate."""

from __future__ import annotations

from typing import Any, Literal, Optional

from mcp.server.fastmcp import FastMCP

from taxjar_mcp import client
from taxjar_mcp.client import BackendError
from taxjar_mcp.tools._common import (
    fail,
    fetch_state_settings,
    iso,
    parse_date,
    read_only,
    resolve_state_code,
    state_name,
    write,
)
from taxjar_mcp.tools._constants import (
    DISTRICT_BY_CODE,
    FREQUENCY_BY_ID,
    FREQUENCY_ID_BY_VALUE,
    NO_SALES_TAX_CODES,
)

STATES_PATH = "/api/account/states"
NEW_STATE_OPTIONS_PATH = "/api/account/states/new"

PaymentSchedule = Literal[
    "annually",
    "quarterly",
    "monthly",
    "semi_annual",
    "fiscal_annual",
    "quarterly_prepay",
    "bimonthly",
]

RemovalReason = Literal[
    "Marketplace is collecting and remitting sales tax on my behalf in this state",
    "Reduce how much I'm spending on AutoFile",
    "No longer have nexus in this state",
    "Manually file going forward",
    "I'm going out of business",
    "Other",
]


def _schedules(frequencies: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Radio options as {payment_schedule, label} in display order."""
    return [
        {"payment_schedule": FREQUENCY_BY_ID.get(option["id"], str(option["id"])), "label": option["label"]}
        for option in frequencies
    ]


def _available_state(option: dict[str, Any]) -> dict[str, Any]:
    default_freight = option["default_freight_taxability"]
    return {
        "state_code": option["state_code"],
        "state_name": option["state_name"],
        "payment_schedules": _schedules(option["frequencies"]),
        "default_shipping_taxability": default_freight,
        # The dropdown is only editable when freight is exempt by default.
        "shipping_taxability_editable": default_freight == "exempt",
    }


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("List Nexus States"))
    def list_nexus_states() -> dict[str, Any]:
        """List every state on the account's nexus footprint (Account → State nexus
        settings, "Your States with Nexus"), as the two tables the page shows.

        `pending_enrollment` is the table headed "Pending Enrollment in AutoFile".
        `not_enrolled` is the page's other table, which has no heading: it holds every state
        that has no PENDING AutoFile enrollment. A state whose AutoFile enrollment is active
        is listed there as well, so being under `not_enrolled` does not say the state is
        outside AutoFile (`tables` repeats this). The page does not show a state's AutoFile
        status; it is on the state's settings (get_state_settings: `autofile_status`).

        Each row has the table's columns: state_code, state_name, has_nexus ("Nexus?"; false
        once nexus was removed), established_on ("Established", or "Started On" in the
        pending table), filing_frequency ("Frequency") and api_enabled ("API": the setting
        "Calculate tax with TaxJar's API", not whether sales tax is collected in the state —
        get_dashboard shows that).

        A state's name on the page opens its settings: get_state_settings.
        """
        data = client.get(STATES_PATH)
        pending = data.get("pending_enrollment", [])
        others = data.get("not_enrolled", [])
        return {
            "pending_enrollment": pending,
            "not_enrolled": others,
            "total": len(pending) + len(others),
            "tables": {
                "pending_enrollment": "Pending Enrollment in AutoFile",
                "not_enrolled": (
                    "(table without a heading) every other state on the account, whatever "
                    "its AutoFile status: a state with an active AutoFile enrollment is "
                    "listed here too"
                ),
            },
        }

    @mcp.tool(annotations=read_only("List States Available for Nexus"))
    def list_available_states_for_nexus(state: Optional[str] = None) -> dict[str, Any]:
        """List the states the "Add State with Nexus" form offers: every US state with a
        sales tax that is not already on the account. For each state it gives the payment
        schedules that state allows (the radio group differs per state), its default
        shipping & handling taxability, and whether that dropdown is editable (only when the
        default is `exempt`).

        Call this before add_nexus_state to pick a valid payment_schedule.

        - state: optional two-letter code or full name. Give it to get that one state's
          entry instead of the whole list (about 40 states). If the form does not offer the
          state, the list is empty and `notes` says why.
        """
        data = client.get(NEW_STATE_OPTIONS_PATH)
        states = [_available_state(option) for option in data.get("available_states", [])]
        if state is None or not state.strip():
            return {"available_states": states, "total": len(states)}
        code = resolve_state_code(state)
        chosen = [option for option in states if option["state_code"] == code]
        result: dict[str, Any] = {
            "available_states": chosen,
            "total": len(chosen),
            "offered_in_all": len(states),
        }
        if not chosen:
            label = f"{state_name(code)} ({code})"
            if code in NO_SALES_TAX_CODES:
                reason = f"{label} has no sales tax, so the form does not offer it."
            else:
                reason = (
                    f"The form does not offer {label}: it lists only states that are not "
                    "on the account yet (list_nexus_states shows the ones that are)."
                )
            result["notes"] = [reason]
        return result

    @mcp.tool(annotations=write("Add Nexus State", destructive=False))
    def add_nexus_state(
        state: str,
        payment_schedule: PaymentSchedule,
        nexus_established: Optional[str] = None,
        shipping_taxability: Optional[Literal["exempt", "taxable"]] = None,
        calculate_sales_tax: bool = True,
        business_name: Optional[str] = None,
        state_tax_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Add a new US state to the nexus footprint (State nexus settings → "Add State with
        Nexus" → "Save Information"). Inserts a nexus state with has_nexus on, not yet
        collecting, not enrolled in AutoFile, and a server-computed next filing due date.

        - state: two-letter code or full name. Must have a sales tax (not DE, MT, NH, OR) and
          not already be on the account — the server rejects a duplicate with 422.
        - payment_schedule: the State Assigned Payment Schedule. One of annually, quarterly,
          monthly, semi_annual, fiscal_annual, quarterly_prepay, bimonthly — but each state
          offers only some of them (see list_available_states_for_nexus); a schedule the
          state does not offer is rejected with 422.
        - nexus_established: optional date nexus was established (YYYY-MM-DD or MM/DD/YYYY).
        - shipping_taxability: `exempt` ("Tax exempt") or `taxable` ("Fully taxed"). Omit to
          use the state's default. It can only be chosen when the state's default is
          `exempt`; for a taxable-by-default state the dropdown is locked to `taxable`.
        - calculate_sales_tax: the "Enable TaxJar's API to calculate sales tax for this
          state" checkbox (default on).
        - business_name / state_tax_id: the form's "State Registered Business Name" and
          "State Tax ID" inputs. They are submitted but NOT saved by the app — set them
          afterwards with schedule_state_business_name_change and update_state_license.
        """
        code = resolve_state_code(state)
        frequency_id = FREQUENCY_ID_BY_VALUE[payment_schedule]
        options = client.get(NEW_STATE_OPTIONS_PATH)
        available = {o["state_code"]: o for o in options.get("available_states", [])}
        option = available.get(code)

        established = iso(parse_date(nexus_established, "nexus_established")) if nexus_established else None

        if option is None:
            # Not offered by the dropdown (already added, or no sales tax): let the server
            # say why, using the district id the dropdown would have carried.
            district_id = DISTRICT_BY_CODE[code]
            freight: Optional[str] = shipping_taxability
        else:
            district_id = option["district_id"]
            default_freight = option["default_freight_taxability"]
            if shipping_taxability is None:
                freight = default_freight
            elif default_freight == "taxable" and shipping_taxability != "taxable":
                fail(
                    f"shipping_taxability: {option['state_name']} taxes shipping & handling by "
                    "default, so the dropdown is locked to 'taxable'. It can only be chosen "
                    "for states whose default is 'exempt'. Omit it or pass 'taxable'."
                )
            else:
                freight = shipping_taxability

        payload = {
            "district_id": district_id,
            "sole_frequency_id": frequency_id,
            "business_name": business_name or None,
            "state_tax_id": state_tax_id or None,
            "nexus_established": established,
            "freight_taxability": freight,
            "calculate_sales_tax": calculate_sales_tax,
        }
        try:
            created = client.post(STATES_PATH, payload)
        except BackendError as exc:
            if option is not None and exc.detail == "Unknown payment schedule.":
                offered = ", ".join(
                    s["payment_schedule"] for s in _schedules(option["frequencies"])
                )
                fail(
                    f"payment_schedule: '{payment_schedule}' is not a schedule "
                    f"{option['state_name']} offers (server: {exc.detail}). "
                    f"{option['state_name']} offers: {offered}."
                )
            raise

        result: dict[str, Any] = {
            "created": created,
            "shipping_taxability": freight,
        }
        ignored = [
            label
            for label, value in (("business_name", business_name), ("state_tax_id", state_tax_id))
            if value
        ]
        if ignored:
            result["notes"] = [
                f"{' and '.join(ignored)} submitted but not saved: the Add State form's "
                "State Registered Business Name / State Tax ID inputs are not persisted. Use "
                "schedule_state_business_name_change and update_state_license on the new state."
            ]
        return result

    @mcp.tool(annotations=write("Remove Nexus in State", destructive=True))
    def remove_nexus(state: str, reason: RemovalReason) -> dict[str, Any]:
        """Remove nexus in a state as of today (state overview → "Remove nexus" → choose a
        reason → "Remove nexus"). The state is flagged removed (has_nexus off, removal date
        and reason stored), its Nexus established date is cleared, API calculations are
        turned off, collecting stops and any AutoFile enrollment is cancelled. The state
        becomes read-only until reinstate_nexus is called.

        - state: a state currently on the account whose nexus has not already been removed.
        - reason: exactly one of the "Primary reason for removing nexus" options:
          "Marketplace is collecting and remitting sales tax on my behalf in this state",
          "Reduce how much I'm spending on AutoFile", "No longer have nexus in this state",
          "Manually file going forward", "I'm going out of business", "Other".
        """
        code = resolve_state_code(state)
        settings = fetch_state_settings(code)
        if settings.get("nexus_removed_on"):
            fail(
                f"Nexus in {state_name(code)} ({code}) was already removed on "
                f"{settings['nexus_removed_on']}; the Remove nexus action is only available "
                "while nexus is established. Use reinstate_nexus to bring it back."
            )
        return {
            "state_settings": client.post(
                f"/api/account/state_settings/{code}/remove_nexus", {"reason": reason}
            )
        }

    @mcp.tool(annotations=write("Reinstate Nexus in State", destructive=True))
    def reinstate_nexus(state: str) -> dict[str, Any]:
        """Reinstate nexus in a state whose nexus was removed (state overview → "Reinstate
        nexus"). Sets has_nexus back on and clears the removal date and reason, which makes
        the state's settings editable again. It does NOT restore what removal cleared: the
        Nexus established date stays empty and API calculations stay off until set again.

        Only available for a state that currently shows "You removed nexus in this state".
        """
        code = resolve_state_code(state)
        settings = fetch_state_settings(code)
        if not settings.get("nexus_removed_on"):
            fail(
                f"Nexus in {state_name(code)} ({code}) is not removed, so there is nothing to "
                "reinstate. The Reinstate button only appears after remove_nexus."
            )
        return {
            "state_settings": client.post(
                f"/api/account/state_settings/{code}/reinstate_nexus"
            )
        }
