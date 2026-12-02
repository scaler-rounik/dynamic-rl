"""Option lists the web UI offers (dropdowns, radios, menus), copied from the frontend.

Sources: ``frontend/lib/geoOptions.ts``, ``frontend/lib/usStates.ts``,
``frontend/components/account/state-settings/*``, ``frontend/components/transactions/types.ts``
and ``backend/app/services/us_states.py``. The tools validate against these so that an agent
cannot write a value the UI could not have produced.
"""

from __future__ import annotations

# 50 states + DC (backend STATE_NAMES) — the states that can carry nexus.
STATE_NAMES: dict[str, str] = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa",
    "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland",
    "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi",
    "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire",
    "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York", "NC": "North Carolina",
    "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania",
    "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee",
    "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington",
    "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming", "DC": "District of Columbia",
}

# TaxJar "district" ids: the 51 entries above alphabetically by NAME (1-51), then Puerto Rico.
DISTRICTS: list[tuple[int, str, str]] = [
    (index + 1, code, name)
    for index, (code, name) in enumerate(sorted(STATE_NAMES.items(), key=lambda item: item[1]))
] + [(52, "PR", "Puerto Rico")]
DISTRICT_BY_CODE: dict[str, int] = {code: district_id for district_id, code, _ in DISTRICTS}
NAME_BY_CODE: dict[str, str] = {code: name for _, code, name in DISTRICTS}
CODE_BY_NAME: dict[str, str] = {name.lower(): code for _, code, name in DISTRICTS}

# States without a sales tax (backend NO_SALES_TAX_CODES): the Add State form never offers them.
NO_SALES_TAX_CODES: frozenset[str] = frozenset({"DE", "MT", "NH", "OR"})

# Payment schedule (filing frequency): radio id on the Add State form -> stored enum value.
FREQUENCY_BY_ID: dict[int, str] = {
    1: "monthly",
    2: "quarterly",
    3: "annually",
    4: "fiscal_annual",
    5: "semi_annual",
    6: "bimonthly",
    7: "quarterly_prepay",
}
FREQUENCY_ID_BY_VALUE: dict[str, int] = {value: fid for fid, value in FREQUENCY_BY_ID.items()}
FREQUENCY_LABELS: dict[str, str] = {
    "annually": "Annual - calendar year, starts in January",
    "monthly": "Monthly - remit every month",
    "quarterly": "Quarterly - remit every quarter",
    "quarterly_prepay": "Quarterly Prepay - quarterly remitted monthly",
    "semi_annual": "Semi-Annual - pay twice a year",
    "fiscal_annual": "Fiscal Annual - fiscal year, starts in July",
    "bimonthly": "Bimonthly - remit every other month",
}
# Months (1-based) on whose 1st a period of each schedule starts.
PERIOD_START_MONTHS: dict[str, list[int]] = {
    "monthly": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12],
    "bimonthly": [1, 3, 5, 7, 9, 11],
    "quarterly": [1, 4, 7, 10],
    "quarterly_prepay": [1, 4, 7, 10],
    "semi_annual": [1, 7],
    "annually": [1],
    "fiscal_annual": [7],
}

# "Primary reason for removing nexus" dropdown.
REMOVAL_REASONS: list[str] = [
    "Marketplace is collecting and remitting sales tax on my behalf in this state",
    "Reduce how much I'm spending on AutoFile",
    "No longer have nexus in this state",
    "Manually file going forward",
    "I'm going out of business",
    "Other",
]

# "Mark exempt" menu: exemption_type sent -> menu label.
MARK_EXEMPT_OPTIONS: dict[str, str] = {
    "wholesale": "Wholesale or Resale Exempt",
    "government": "Government Entity Exempt",
    "entity": "Entity Exempt",
    "non_exempt": "Not exempt",
}

# Business Profile "Country" dropdown (value -> label), in display order.
COUNTRY_OPTIONS: dict[str, str] = {
    "US": "United States", "CA": "Canada", "AU": "Australia", "AT": "Austria", "BE": "Belgium",
    "BG": "Bulgaria", "HR": "Croatia", "CY": "Cyprus", "CZ": "Czech Republic", "DK": "Denmark",
    "EE": "Estonia", "FI": "Finland", "FR": "France", "DE": "Germany", "EL": "Greece",
    "HK": "Hong Kong", "HU": "Hungary", "IE": "Ireland", "IT": "Italy", "LV": "Latvia",
    "LT": "Lithuania", "LU": "Luxembourg", "MT": "Malta", "NL": "Netherlands",
    "NZ": "New Zealand", "NO": "Norway", "PL": "Poland", "PT": "Portugal", "RO": "Romania",
    "SK": "Slovakia", "SI": "Slovenia", "ES": "Spain", "SE": "Sweden", "CH": "Switzerland",
    "AE": "United Arab Emirates", "UK": "United Kingdom",
}
# Countries for which the State/Province dropdown is enabled.
STATE_ENABLED_COUNTRIES = {"US", "CA"}

# Business Profile "State" dropdown (value -> label): US states, DC, PR and Canadian provinces
# in one list. Note the UI's value for Yukon is "YTA".
PROFILE_STATE_OPTIONS: dict[str, str] = {
    "AL": "Alabama", "AK": "Alaska", "AB": "Alberta", "AZ": "Arizona", "AR": "Arkansas",
    "BC": "British Columbia", "CA": "California", "CO": "Colorado", "CT": "Connecticut",
    "DE": "Delaware", "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa",
    "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MB": "Manitoba",
    "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota",
    "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NB": "New Brunswick", "NL": "Newfoundland and Labrador", "NH": "New Hampshire",
    "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York", "NC": "North Carolina",
    "ND": "North Dakota", "NT": "Northwest Territories", "NS": "Nova Scotia", "NU": "Nunavut",
    "OH": "Ohio", "OK": "Oklahoma", "ON": "Ontario", "OR": "Oregon", "PA": "Pennsylvania",
    "PE": "Prince Edward Island", "PR": "Puerto Rico", "QC": "Quebec", "RI": "Rhode Island",
    "SK": "Saskatchewan", "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee",
    "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington",
    "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming", "YTA": "Yukon",
}

# Length limits enforced by the forms / the server.
FORM_TEXT_MAX = 255  # maxlength on every text input
NAME_MAX = 124  # first/last name: longer values make the profile save fail with HTTP 500
FILING_DESCRIPTION_MAX = 255  # maxlength on the Description/notes textarea
