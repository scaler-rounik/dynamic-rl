"""Per-country postal-code validation mirroring TaxJar's ship-from address rules.

Reverse-engineered 1:1 from the live app (POST /account). Behavior verified:

* Formats come from the `validates_zipcode` gem's CLDR regex collection.
* On an invalid postal code TaxJar renders:
    "Postal code for your ship from address should be '<example>'"
  where `<example>` is a human example for that country. For a handful of
  countries TaxJar has no example string and instead echoes the raw regex,
  e.g. Czechia -> "(?-mix:\\d{3}[ ]?\\d{2})" — this quirk is reproduced exactly.
* Great Britain is rejected outright with "Country code is not included in the
  list" (GB is not an accepted ship-from country), regardless of the zip.
* Ireland, Hong Kong and the UAE apply NO postal validation (any value passes).
* Any country without a rule below accepts any postal code.
* A blank/whitespace-only postal code is accepted (no format check).
* Only the ship-from address is validated; the billing address is never
  format-checked by the reference.
"""

from __future__ import annotations

import re
from typing import NamedTuple, Optional

# Country codes that are present in the ship-from dropdown but which TaxJar's
# backend refuses with "Country code is not included in the list".
UNSUPPORTED_COUNTRY_CODES = {"GB"}


class PostalRule(NamedTuple):
    regex: re.Pattern[str]
    # The example string TaxJar shows in the error. When None, TaxJar falls back
    # to echoing the raw (?-mix:...) regex inspect string instead of an example.
    example: Optional[str]
    # The literal regex body TaxJar inspects when it has no example (matches
    # Ruby's Regexp#inspect: "(?-mix:<body>)").
    regex_source: str


def _rule(pattern: str, example: Optional[str], regex_source: str) -> PostalRule:
    return PostalRule(re.compile(pattern), example, regex_source)


# Keyed by ISO alpha-2 country code. Patterns are the Python equivalents of the
# gem's Ruby regexes (\A -> ^, \z -> $). Examples are the exact strings observed
# live; a None example means TaxJar echoes `regex_source` instead.
POSTAL_RULES: dict[str, PostalRule] = {
    "US": _rule(r"^\d{5}([ \-](?:\d{4}|\d{6}))?$", "90001', '02201-1020' or '022011020", r"\d{5}([ \-](?:\d{4}|\d{6}))?"),
    "CA": _rule(
        r"^[ABCEGHJKLMNPRSTVXY]\d[ABCEGHJ-NPRSTV-Z][ ]?\d[ABCEGHJ-NPRSTV-Z]\d$",
        "K1A 0B1' or 'K8N5W6",
        r"[ABCEGHJKLMNPRSTVXY]\d[ABCEGHJ-NPRSTV-Z][ ]?\d[ABCEGHJ-NPRSTV-Z]\d",
    ),
    "AU": _rule(r"^\d{4}$", "1234", r"\d{4}"),
    "AT": _rule(r"^\d{4}$", "1234", r"\d{4}"),
    "BE": _rule(r"^\d{4}$", "1234", r"\d{4}"),
    "BG": _rule(r"^\d{4}$", "1234", r"\d{4}"),
    "HR": _rule(r"^\d{5}$", "12345", r"\d{5}"),
    "CY": _rule(r"^\d{4}$", "1234", r"\d{4}"),
    "CZ": _rule(r"^[1-7][0-9]{2}[ ]?\d{2}$", None, r"\d{3}[ ]?\d{2}"),
    "DK": _rule(r"^\d{4}$", "1234", r"\d{4}"),
    "EE": _rule(r"^\d{5}$", "12345", r"\d{5}"),
    "FI": _rule(r"^\d{5}$", "12345", r"\d{5}"),
    "FR": _rule(r"^\d{5}$", "12 345' or '12345", r"\d{5}"),
    "DE": _rule(r"^\d{5}$", "12345", r"\d{5}"),
    "GR": _rule(r"^\d{3}[ ]?\d{2}$", None, r"\d{3}[ ]?\d{2}"),
    "HU": _rule(r"^\d{4}$", "1234", r"\d{4}"),
    "IT": _rule(r"^\d{5}$", "12345", r"\d{5}"),
    "LV": _rule(r"^(LV[\- ]?)?\d{4}$", "1234", r"(LV[\- ]?)?\d{4}"),
    "LT": _rule(r"^(LT[\- ]?)?\d{5}$", "12345", r"(LT[\- ]?)?\d{5}"),
    "LU": _rule(r"^(L[\- ]?)?\d{4}$", "1234", r"(L[\- ]?)?\d{4}"),
    "MT": _rule(r"^[A-Z]{3}[ ]?\d{2,4}$", None, r"[A-Z]{3}[ ]?\d{2,4}"),
    "NL": _rule(r"^[1-9]\d{3}[ ]?(S[BCE-RT-Z]|[A-RT-Z][A-Z])$", "1234 AB' or '1234AB", r"[1-9]\d{3}[ ]?(S[BCE-RT-Z]|[A-RT-Z][A-Z])"),
    "NZ": _rule(r"^\d{4}$", "1234", r"\d{4}"),
    "NO": _rule(r"^\d{4}$", "1234", r"\d{4}"),
    "PL": _rule(r"^\d{2}[ -]?\d{3}$", None, r"\d{2}-\d{3}"),
    "PT": _rule(r"^\d{4}([\-]\d{3})?$", "1234-567' or '1234", r"\d{4}([\-]\d{3})?"),
    "RO": _rule(r"^\d{6}$", "123456", r"\d{6}"),
    "SK": _rule(r"^[089]\d{2}[ ]?\d{2}$", None, r"\d{3}[ ]?\d{2}"),
    "SI": _rule(r"^\d{4}$", "1234", r"\d{4}"),
    "ES": _rule(r"^\d{5}$", "12345", r"\d{5}"),
    "SE": _rule(r"^\d{3}[ ]?\d{2}$", "123 45' or '12345", r"\d{3}[ ]?\d{2}"),
    "CH": _rule(r"^\d{4}$", "1234", r"\d{4}"),
}


def postal_error(country_code: str, postal_code: str, *, field_label: str) -> Optional[str]:
    """Return the TaxJar error string for an invalid postal code, else None.

    `field_label` is the human phrase TaxJar uses for the address, e.g.
    "ship from address" or "billing address".
    """
    code = (country_code or "").strip().upper()

    if code in UNSUPPORTED_COUNTRY_CODES:
        return "Country code is not included in the list"

    value = (postal_code or "").strip()
    if not value:
        # A blank postal code is accepted (the reference skips format checks
        # when the field is empty).
        return None

    rule = POSTAL_RULES.get(code)
    if rule is None:
        # No rule for this country (e.g. IE, HK, AE) -> anything is accepted.
        return None

    if rule.regex.match(value):
        return None

    expected = f"'{rule.example}'" if rule.example is not None else f"(?-mix:{rule.regex_source})"
    return f"Postal code for your {field_label} should be {expected}"
