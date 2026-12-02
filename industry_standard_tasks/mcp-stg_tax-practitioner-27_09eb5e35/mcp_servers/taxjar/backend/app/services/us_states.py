"""US state code → display name mapping."""

from __future__ import annotations

from typing import Literal

STATE_NAMES: dict[str, str] = {
    "AL": "Alabama",
    "AK": "Alaska",
    "AZ": "Arizona",
    "AR": "Arkansas",
    "CA": "California",
    "CO": "Colorado",
    "CT": "Connecticut",
    "DE": "Delaware",
    "FL": "Florida",
    "GA": "Georgia",
    "HI": "Hawaii",
    "ID": "Idaho",
    "IL": "Illinois",
    "IN": "Indiana",
    "IA": "Iowa",
    "KS": "Kansas",
    "KY": "Kentucky",
    "LA": "Louisiana",
    "ME": "Maine",
    "MD": "Maryland",
    "MA": "Massachusetts",
    "MI": "Michigan",
    "MN": "Minnesota",
    "MS": "Mississippi",
    "MO": "Missouri",
    "MT": "Montana",
    "NE": "Nebraska",
    "NV": "Nevada",
    "NH": "New Hampshire",
    "NJ": "New Jersey",
    "NM": "New Mexico",
    "NY": "New York",
    "NC": "North Carolina",
    "ND": "North Dakota",
    "OH": "Ohio",
    "OK": "Oklahoma",
    "OR": "Oregon",
    "PA": "Pennsylvania",
    "RI": "Rhode Island",
    "SC": "South Carolina",
    "SD": "South Dakota",
    "TN": "Tennessee",
    "TX": "Texas",
    "UT": "Utah",
    "VT": "Vermont",
    "VA": "Virginia",
    "WA": "Washington",
    "WV": "West Virginia",
    "WI": "Wisconsin",
    "WY": "Wyoming",
    "DC": "District of Columbia",
}


def state_name(code: str) -> str:
    """Return the display name for a two-letter state code."""
    return STATE_NAMES.get(code.upper(), code)


# TaxJar "district" ids: the 50 states + DC alphabetically by name (1-51),
# then Puerto Rico (52). Matches the ids used by app.taxjar.com's Add State form.
_ALPHABETICAL = sorted(STATE_NAMES.items(), key=lambda item: item[1])
DISTRICTS: list[tuple[int, str, str]] = [
    (index + 1, code, name) for index, (code, name) in enumerate(_ALPHABETICAL)
] + [(52, "PR", "Puerto Rico")]

DISTRICT_BY_ID: dict[int, tuple[str, str]] = {
    district_id: (code, name) for district_id, code, name in DISTRICTS
}

# Reverse lookup: state code → district id (for nexus-scoped dropdowns).
DISTRICT_BY_CODE: dict[str, int] = {
    code: district_id for district_id, code, _name in DISTRICTS
}

# States with no state-level sales tax — never offered in the Add State form.
NO_SALES_TAX_CODES = {"DE", "MT", "NH", "OR"}


# --- State Assigned Payment Schedule (Add State form) -----------------------
# The "State Assigned Payment Schedule" radio options are per-state: TaxJar's
# /frequencies?district_id= endpoint returns a different subset (in a specific
# order) for each state. Captured 1:1 from app.taxjar.com.

# Canonical frequency-id → label (the default label for each of the 7 ids).
FREQUENCY_LABELS: dict[int, str] = {
    1: "Monthly - remit every month",
    2: "Quarterly - remit every quarter",
    3: "Annual - calendar year, starts in January",
    4: "Fiscal Annual - fiscal year, starts in July",
    5: "Semi-Annual - pay twice a year",
    6: "Bimonthly - remit every other month",
    7: "Quarterly Prepay - quarterly remitted monthly",
}

# Per-state override of a frequency label (e.g. New York's annual filing runs
# March 1 – February 28 rather than the calendar year).
FREQUENCY_LABEL_OVERRIDES: dict[tuple[str, int], str] = {
    ("NY", 3): "Annual - March 1 through February 28",
}

# Allowed frequency ids per state, in the exact display order the reference uses.
STATE_FREQUENCY_IDS: dict[str, list[int]] = {
    "AL": [3, 2, 1],
    "AK": [3, 2, 1],
    "AZ": [3, 2, 1],
    "AR": [3, 2, 1],
    "CA": [3, 4, 5, 2, 1, 7],
    "CO": [3, 2, 1],
    "CT": [3, 2, 1],
    "DC": [3, 2, 1],
    "FL": [3, 5, 2, 1],
    "GA": [3, 2, 1],
    "HI": [3, 5, 2, 1],
    "ID": [3, 5, 2, 1],
    "IL": [3, 2, 1],
    "IN": [3, 4, 1],
    "IA": [3, 2, 1, 7],
    "KS": [3, 2, 1],
    "KY": [3, 4, 2, 1],
    "LA": [2, 1],
    "ME": [3, 5, 2, 1],
    "MD": [3, 4, 5, 2, 1],
    "MA": [3, 2, 1],
    "MI": [3, 2, 1],
    "MN": [3, 2, 1],
    "MS": [3, 2, 1],
    "MO": [3, 2, 1],
    "NE": [3, 2, 1],
    "NV": [3, 2, 1],
    "NJ": [3, 2, 1, 7],
    "NM": [5, 2, 1],
    "NY": [3, 2, 7],
    "NC": [2, 1],
    "ND": [3, 5, 2, 1],
    "OH": [3, 5, 1],
    "OK": [3, 5, 2, 1],
    "PA": [3, 5, 2, 1],
    "RI": [3, 2, 1],
    "SC": [3, 2, 1],
    "SD": [3, 5, 2, 6, 1],
    "TN": [3, 4, 2, 1],
    "TX": [3, 2, 1],
    "UT": [3, 2, 1],
    "VT": [3, 2, 1],
    "VA": [3, 2, 1],
    "WA": [3, 2, 1],
    "WV": [3, 2, 1],
    "WI": [3, 2, 1],
    "WY": [3, 2, 1],
    "PR": [1],
}

# The full frequency list shown before any state is chosen (reference Add State
# screen renders all seven options in this order: Annual, Quarterly, Monthly,
# Semi-Annual, Fiscal Annual, Quarterly Prepay, Bimonthly).
DEFAULT_FREQUENCY_IDS: list[int] = [3, 2, 1, 5, 4, 7, 6]


def frequency_label(code: str, frequency_id: int) -> str:
    """Label for a frequency id, applying any per-state override."""
    override = FREQUENCY_LABEL_OVERRIDES.get((code.upper(), frequency_id))
    return override or FREQUENCY_LABELS[frequency_id]


# Fallback frequency triple for any state absent from STATE_FREQUENCY_IDS
# (currently none — every taxable state is mapped explicitly). Kept separate
# from DEFAULT_FREQUENCY_IDS, which drives the no-selection Add State view.
_FALLBACK_FREQUENCY_IDS: list[int] = [3, 2, 1]


def state_frequencies(code: str) -> list[tuple[int, str]]:
    """Ordered (id, label) frequency options for a state's payment schedule."""
    ids = STATE_FREQUENCY_IDS.get(code.upper(), _FALLBACK_FREQUENCY_IDS)
    return [(fid, frequency_label(code, fid)) for fid in ids]

# States where shipping & handling is EXEMPT by default. On the Add State form
# these let the user change the freight taxability; every other (taxable-by-
# default) state locks the dropdown. Sampled from app.taxjar.com.
FREIGHT_EXEMPT_BY_DEFAULT = {
    "AL", "AZ", "CA", "CO", "ID", "IL", "IA", "KS", "ME", "MD",
    "MA", "MI", "MO", "NV", "OK", "UT", "VA", "WY",
}


def default_freight_taxability(code: str) -> Literal["exempt", "taxable"]:
    """"exempt" (dropdown editable) or "taxable" (dropdown locked) per state."""
    return "exempt" if code.upper() in FREIGHT_EXEMPT_BY_DEFAULT else "taxable"


# Origin-based sourcing states. For these, TaxJar locks API calculations and
# hides the sourcing / shipping-taxability rows on the state overview screen.
ORIGIN_SOURCING_CODES = {
    "AZ", "CA", "IL", "MS", "MO", "NM", "OH", "PA", "TN", "TX", "UT", "VA",
}

# Origin-listed states that nonetheless let merchants CHOOSE their sourcing
# (destination ↔ modified-origin). California is the documented exception: it is
# origin-based but exposes the sourcing/freight controls. These states are
# "choice states" regardless of their currently-stored value.
CHOICE_SOURCING_CODES = {"CA"}


def is_choice_sourcing_state(code: str) -> bool:
    """Whether a state lets the merchant choose sourcing (controls unlocked).

    True for every non-origin (destination) state and for the origin-listed
    exceptions in :data:`CHOICE_SOURCING_CODES` (California). Determined by state
    capability, independent of any currently-stored ``tax_source`` value, so an
    unset/origin CA row is still treated as choice-capable.
    """
    up = code.upper()
    return up not in ORIGIN_SOURCING_CODES or up in CHOICE_SOURCING_CODES


def allowed_tax_sources(code: str) -> set[str]:
    """Sourcing values a state may be assigned via the update contract.

    Choice states accept ``destination`` / ``modified_origin``; pure-origin
    states (e.g. TN) accept only ``origin``. Guards against a direct request
    flipping a pure-origin state into an API-editable source.
    """
    if is_choice_sourcing_state(code):
        return {"destination", "modified_origin"}
    return {"origin"}


def default_tax_source(code: str) -> Literal["origin", "destination", "modified_origin"]:
    """Default sourcing method for a state.

    California is origin-listed but a choice state, so it defaults to
    ``modified_origin`` (a choice-compatible value) rather than ``origin`` — this
    keeps its sourcing/freight controls visible when no value is yet stored.
    """
    up = code.upper()
    if up in CHOICE_SOURCING_CODES:
        return "modified_origin"
    return "origin" if up in ORIGIN_SOURCING_CODES else "destination"


# Per-state "How to file" links for the Record-a-filing sidebar. The "Visit
# website" / "View form" actions are intentionally disabled in the UI (shown as
# unavailable), so no outbound state-website URLs are stored here.
FILING_INSTRUCTION_LINKS: dict[str, tuple[str, str]] = {}


def filing_instruction_links(code: str) -> tuple[str | None, str | None]:
    """Return (online-filing URL, physical-form URL) for a state, or (None, None).

    Always ``(None, None)`` — the filing-instruction actions are disabled in the
    UI, so no external state-website links are surfaced.
    """
    return FILING_INSTRUCTION_LINKS.get(code.upper(), (None, None))
