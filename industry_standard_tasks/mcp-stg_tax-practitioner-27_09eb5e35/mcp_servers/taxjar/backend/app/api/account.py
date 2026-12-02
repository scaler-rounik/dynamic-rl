"""Account settings endpoints: nexus states list, add-state flow, profile."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Optional

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.account import Address, BusinessProfile, User
from app.models.enums import (
    AutofileEnrollmentStatus,
    FilingFrequency,
    TaxSource,
    UserRole,
    UserStatus,
)
from app.models.nexus import AutofileEnrollment, NexusAddress, NexusState
from app.services.schedule_change import (
    ScheduleChangeKind,
    classify_schedule_change,
)
from app.schemas.account import (
    AccountNexusStateSchema,
    AccountProfileResponse,
    AccountStatesResponse,
    AccountUserSchema,
    AddressSchema,
    AvailableStateSchema,
    CreateStateRequest,
    FrequencyOptionSchema,
    InviteUserRequest,
    NewStateOptionsResponse,
    NotificationPreferencesResponse,
    RemoveNexusRequest,
    StateSettingsResponse,
    UpdateAccountProfileRequest,
    UpdateAddressRequest,
    UpdateNotificationPreferencesRequest,
    UpdateStateSettingRequest,
)
from app.services.us_states import (
    DEFAULT_FREQUENCY_IDS,
    DISTRICT_BY_ID,
    DISTRICTS,
    FREQUENCY_LABELS,
    NO_SALES_TAX_CODES,
    allowed_tax_sources,
    default_freight_taxability,
    default_tax_source,
    is_choice_sourcing_state,
    state_frequencies,
    state_name,
)
from app.utils.postal_codes import postal_error

router = APIRouter(prefix="/account", tags=["account"])

# Pragmatic email shape check (avoids adding the email-validator dependency).
_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
# Federal Tax ID: EIN (XX-XXXXXXX) or SSN (XXX-XX-XXXX), with dashes.
_FEDERAL_TAX_ID_RE = re.compile(r"^(\d{2}-\d{7}|\d{3}-\d{2}-\d{4})$")
# A first/last name longer than this overflows storage and fails the save.
_NAME_MAX_LENGTH = 124

# Radio ids used by the reference Add State form, in display order.
FREQUENCY_OPTIONS: list[tuple[int, str, FilingFrequency]] = [
    (3, "Annual - calendar year, starts in January", FilingFrequency.annually),
    (2, "Quarterly - remit every quarter", FilingFrequency.quarterly),
    (1, "Monthly - remit every month", FilingFrequency.monthly),
    (5, "Semi-Annual - pay twice a year", FilingFrequency.semi_annual),
    (4, "Fiscal Annual - fiscal year, starts in July", FilingFrequency.fiscal_annual),
    (7, "Quarterly Prepay - quarterly remitted monthly", FilingFrequency.quarterly_prepay),
    (6, "Bimonthly - remit every other month", FilingFrequency.bimonthly),
]
FREQUENCY_BY_ID = {option[0]: option[2] for option in FREQUENCY_OPTIONS}


def _row(ns: NexusState) -> AccountNexusStateSchema:
    return AccountNexusStateSchema(
        state_code=ns.state,
        state_name=state_name(ns.state),
        has_nexus=ns.has_nexus,
        established_on=ns.established_on,
        filing_frequency=ns.filing_frequency.value if ns.filing_frequency else None,
        api_enabled=ns.api_enabled,
    )


@router.get("/states", response_model=AccountStatesResponse)
def get_account_states(db: Session = DbSession) -> AccountStatesResponse:
    """Nexus states split into AutoFile-pending and not-enrolled tables."""
    states = db.query(NexusState).all()
    pending_ids = {
        enrollment.nexus_state_id
        for enrollment in db.query(AutofileEnrollment).filter(
            AutofileEnrollment.status == AutofileEnrollmentStatus.pending
        )
    }
    pending = [ns for ns in states if ns.id in pending_ids]
    others = [ns for ns in states if ns.id not in pending_ids]
    by_name = lambda ns: state_name(ns.state)  # noqa: E731
    return AccountStatesResponse(
        pending_enrollment=[_row(ns) for ns in sorted(pending, key=by_name)],
        not_enrolled=[_row(ns) for ns in sorted(others, key=by_name)],
    )


@router.get("/states/new", response_model=NewStateOptionsResponse)
def get_new_state_options(db: Session = DbSession) -> NewStateOptionsResponse:
    """Dropdown + radio options for the Add State form."""
    taken = {ns.state for ns in db.query(NexusState.state)}
    available = [
        AvailableStateSchema(
            district_id=did,
            state_code=code,
            state_name=name,
            default_freight_taxability=default_freight_taxability(code),
            frequencies=[
                FrequencyOptionSchema(id=fid, label=label)
                for fid, label in state_frequencies(code)
            ],
        )
        for did, code, name in DISTRICTS
        if code not in taken and code not in NO_SALES_TAX_CODES
    ]
    return NewStateOptionsResponse(
        available_states=available,
        # Default subset shown before any state is chosen (Annual/Quarterly/Monthly).
        frequencies=[
            FrequencyOptionSchema(id=fid, label=FREQUENCY_LABELS[fid])
            for fid in DEFAULT_FREQUENCY_IDS
        ],
    )


def _next_filing_due(frequency: FilingFrequency, today: date) -> date:
    """Approximate next filing due date (20th after the period closes)."""
    year, month = today.year, today.month
    if frequency in (FilingFrequency.monthly, FilingFrequency.quarterly_prepay):
        month += 1
    elif frequency == FilingFrequency.bimonthly:
        month += 2
    elif frequency == FilingFrequency.quarterly:
        month = ((month - 1) // 3 + 1) * 3 + 1
    elif frequency == FilingFrequency.semi_annual:
        month = 7 if month < 7 else 13
    elif frequency == FilingFrequency.fiscal_annual:
        # Fiscal year starts in July → next July 20 (this year or next).
        month = 7 if month < 7 else 19
    else:  # annually — calendar year, due next January
        month = 13
    if month > 12:
        month -= 12
        year += 1
    return date(year, month, 20)


@router.post("/states", response_model=AccountNexusStateSchema, status_code=201)
def create_account_state(
    payload: CreateStateRequest, db: Session = DbSession
) -> AccountNexusStateSchema:
    """Add a new state with nexus (the Add State form submit)."""
    district = DISTRICT_BY_ID.get(payload.district_id)
    if district is None:
        raise HTTPException(status_code=422, detail="Unknown state selected.")
    code, _name = district
    if code in NO_SALES_TAX_CODES:
        raise HTTPException(status_code=422, detail="State has no sales tax.")
    if db.query(NexusState).filter(NexusState.state == code).first():
        raise HTTPException(status_code=422, detail="State already has nexus.")
    frequency = FREQUENCY_BY_ID.get(payload.sole_frequency_id)
    if frequency is None:
        raise HTTPException(status_code=422, detail="Unknown payment schedule.")
    # The payment schedule must be one the selected state actually offers.
    allowed_frequency_ids = {fid for fid, _label in state_frequencies(code)}
    if payload.sole_frequency_id not in allowed_frequency_ids:
        raise HTTPException(status_code=422, detail="Unknown payment schedule.")

    today = datetime.utcnow().date()
    # Fall back to the state's default freight taxability when the client omits it.
    freight = payload.freight_taxability or default_freight_taxability(code)
    ns = NexusState(
        state=code,
        has_nexus=True,
        established_on=payload.nexus_established,
        filing_frequency=frequency,
        api_enabled=payload.calculate_sales_tax,
        is_collecting=False,
        shipping_taxable=freight == "taxable",
        next_filing_due=_next_filing_due(frequency, today),
        autofile_enrolled=False,
    )
    db.add(ns)
    db.commit()
    db.refresh(ns)
    return _row(ns)


def _primary_nexus_link(db: Session, ns: NexusState) -> Optional[NexusAddress]:
    return (
        db.query(NexusAddress)
        .filter(NexusAddress.nexus_state_id == ns.id, NexusAddress.is_primary.is_(True))
        .first()
    )


def _primary_nexus_address(db: Session, ns: NexusState) -> Optional[Address]:
    link = _primary_nexus_link(db, ns)
    return link.address if link else None


def _state_settings(db: Session, ns: NexusState) -> "StateSettingsResponse":
    enrollment = (
        db.query(AutofileEnrollment)
        .filter(AutofileEnrollment.nexus_state_id == ns.id)
        .first()
    )
    autofile_status: Optional[str] = None
    autofile_enrolled_on = None
    cost = 55.0
    if enrollment and enrollment.status != AutofileEnrollmentStatus.not_enrolled:
        autofile_status = enrollment.status.value
        autofile_enrolled_on = (
            enrollment.enrolled_at.date() if enrollment.enrolled_at else None
        )
        cost = float(enrollment.cost_per_filing)

    tax_source = ns.tax_source.value if ns.tax_source else default_tax_source(ns.state)
    # States that let the merchant choose sourcing (destination ↔ modified-origin)
    # keep API calcs editable and show the sourcing/freight rows. Pure-origin
    # states (e.g. TN) lock API calcs and hide those rows. Capability is derived
    # from the state itself — not the stored value — so an unset/origin California
    # row (a documented choice exception) still shows its controls.
    is_choice_state = is_choice_sourcing_state(ns.state)

    return StateSettingsResponse(
        state_code=ns.state,
        state_name=state_name(ns.state),
        tax_source=tax_source,
        autofile_status=autofile_status,  # type: ignore[arg-type]
        autofile_enrolled_on=autofile_enrolled_on,
        cost_per_filing=cost,
        payment_schedule=ns.filing_frequency.value if ns.filing_frequency else None,
        payment_schedule_options=[
            FREQUENCY_BY_ID[fid].value for fid, _label in state_frequencies(ns.state)
        ],
        scheduled_frequency=(
            ns.scheduled_frequency.value if ns.scheduled_frequency else None
        ),
        scheduled_frequency_on=ns.scheduled_frequency_on,
        business_name=ns.business_name,
        scheduled_business_name=ns.scheduled_business_name,
        scheduled_business_name_on=ns.scheduled_business_name_on,
        nexus_established=ns.established_on,
        nexus_removed_on=ns.nexus_removed_on,
        nexus_removal_reason=ns.nexus_removal_reason,
        license_type=ns.license_type,
        license_effective_on=ns.license_effective_on,
        state_tax_id=ns.state_tax_id,
        api_enabled=ns.api_enabled,
        shipping_taxable=ns.shipping_taxable,
        scheduled_shipping_taxable=ns.scheduled_shipping_taxable,
        scheduled_shipping_taxable_on=ns.scheduled_shipping_taxable_on,
        default_freight_taxability=default_freight_taxability(ns.state),
        api_editable=is_choice_state,
        show_sourcing_freight=is_choice_state,
        nexus_address=_address_schema(_primary_nexus_address(db, ns)),
    )


def _require_nexus_state(db: Session, code: str) -> NexusState:
    ns = (
        db.query(NexusState)
        .filter(NexusState.state == code.upper())
        .first()
    )
    if ns is None:
        raise HTTPException(status_code=404, detail="No nexus in this state.")
    return ns


@router.get("/state_settings/{code}", response_model=StateSettingsResponse)
def get_state_settings(code: str, db: Session = DbSession) -> StateSettingsResponse:
    """Full state overview screen for a single state."""
    return _state_settings(db, _require_nexus_state(db, code))


@router.patch("/state_settings/{code}", response_model=StateSettingsResponse)
def update_state_settings(
    code: str, payload: UpdateStateSettingRequest, db: Session = DbSession
) -> StateSettingsResponse:
    """Apply a single Edit <setting> screen's change to the state."""
    ns = _require_nexus_state(db, code)
    fields_set = payload.model_fields_set

    # "Delete scheduled change" clears any pending payment-schedule change.
    if payload.clear_scheduled_frequency:
        ns.scheduled_frequency = None
        ns.scheduled_frequency_on = None
    elif payload.payment_schedule is not None:
        # A scheduled payment-schedule change is incomplete without its effective
        # date, so reject the combination rather than persisting a null date.
        if payload.payment_schedule_effective_on is None:
            raise HTTPException(
                status_code=422,
                detail="An effective date is required for a scheduled frequency change.",
            )
        new_schedule = FilingFrequency(payload.payment_schedule)
        # Mirror the reference server: the effective date snaps to its period
        # start. A date on-or-after today that isn't itself a period start is a
        # "mixed schedule" and is rejected. A snapped date in the current/past
        # period applies immediately; a future period start is scheduled.
        kind, effective_on = classify_schedule_change(
            new_schedule, payload.payment_schedule_effective_on, date.today()
        )
        if kind is ScheduleChangeKind.INVALID:
            raise HTTPException(
                status_code=422,
                detail="The chosen date is not valid for the current payment schedule.",
            )
        if kind is ScheduleChangeKind.IMMEDIATE:
            # Backdated into the current open period → apply now and clear any
            # previously-pending change.
            ns.filing_frequency = new_schedule
            ns.scheduled_frequency = None
            ns.scheduled_frequency_on = None
        else:  # SCHEDULED — future period start
            ns.scheduled_frequency = new_schedule
            ns.scheduled_frequency_on = effective_on
    elif payload.payment_schedule_effective_on is not None:
        # An effective date without a schedule is an incomplete change.
        raise HTTPException(
            status_code=422,
            detail="A frequency must accompany a payment-schedule effective date.",
        )
    if payload.business_name is not None:
        # A business-name change carries an effective date, so it is stored as a
        # *scheduled* change to be applied on that date rather than immediately.
        if payload.business_name_effective_on is None:
            raise HTTPException(
                status_code=422,
                detail="An effective date is required for a business-name change.",
            )
        ns.scheduled_business_name = payload.business_name.strip() or None
        ns.scheduled_business_name_on = payload.business_name_effective_on
    if payload.clear_nexus_established:
        ns.established_on = None
    elif payload.nexus_established is not None:
        ns.established_on = payload.nexus_established
    # license_type: an explicitly-sent value (incl. null) is honored so the field
    # can be cleared; an omitted field is left untouched.
    if "license_type" in fields_set:
        ns.license_type = payload.license_type
    if payload.clear_license_effective_on:
        ns.license_effective_on = None
    elif "license_effective_on" in fields_set:
        ns.license_effective_on = payload.license_effective_on
    if payload.state_tax_id is not None:
        ns.state_tax_id = payload.state_tax_id.strip() or None
    if payload.api_enabled is not None:
        ns.api_enabled = payload.api_enabled
    if payload.tax_source is not None:
        # Enforce sourcing rules server-side: a pure-origin state (e.g. TN) must
        # not be flipped to destination/modified-origin via a direct request.
        if payload.tax_source not in allowed_tax_sources(ns.state):
            raise HTTPException(
                status_code=422,
                detail=f"'{payload.tax_source}' is not a valid sourcing method for {ns.state}.",
            )
        ns.tax_source = TaxSource(payload.tax_source)
        # Keep the primary nexus link's sourcing in step with the state's, so an
        # existing link doesn't retain a stale, conflicting tax_source.
        primary_link = _primary_nexus_link(db, ns)
        if primary_link is not None:
            primary_link.tax_source = ns.tax_source
    if payload.shipping_taxable is not None:
        # A freight-taxability change carries an effective date, so it is stored as
        # a *scheduled* change to be applied on that date rather than immediately.
        if payload.shipping_taxable_effective_on is None:
            raise HTTPException(
                status_code=422,
                detail="An effective date is required for a freight-taxability change.",
            )
        ns.scheduled_shipping_taxable = payload.shipping_taxable
        ns.scheduled_shipping_taxable_on = payload.shipping_taxable_effective_on
    if payload.nexus_address is not None:
        address_data = payload.nexus_address
        existing = _primary_nexus_address(db, ns)
        address = _apply_address(existing, address_data)
        if existing is None:
            db.add(address)
            db.flush()
            db.add(
                NexusAddress(
                    nexus_state_id=ns.id,
                    address_id=address.id,
                    is_primary=True,
                    tax_source=ns.tax_source,
                )
            )

    db.commit()
    db.refresh(ns)
    return _state_settings(db, ns)


@router.post("/state_settings/{code}/remove_nexus", response_model=StateSettingsResponse)
def remove_nexus(
    code: str, payload: RemoveNexusRequest, db: Session = DbSession
) -> StateSettingsResponse:
    """Remove nexus in a state: flags the state removed (as of today), clears the
    established date, cancels any AutoFile enrollment and turns off API calcs."""
    ns = _require_nexus_state(db, code)
    ns.has_nexus = False
    ns.nexus_removed_on = date.today()
    ns.nexus_removal_reason = payload.reason
    ns.established_on = None
    ns.is_collecting = False
    ns.api_enabled = False
    ns.autofile_enrolled = False
    enrollment = (
        db.query(AutofileEnrollment)
        .filter(AutofileEnrollment.nexus_state_id == ns.id)
        .first()
    )
    if enrollment:
        enrollment.status = AutofileEnrollmentStatus.not_enrolled
    db.commit()
    db.refresh(ns)
    return _state_settings(db, ns)


@router.post("/state_settings/{code}/reinstate_nexus", response_model=StateSettingsResponse)
def reinstate_nexus(code: str, db: Session = DbSession) -> StateSettingsResponse:
    """Reinstate nexus in a state removed earlier (re-enables editing)."""
    ns = _require_nexus_state(db, code)
    ns.has_nexus = True
    ns.nexus_removed_on = None
    ns.nexus_removal_reason = None
    db.commit()
    db.refresh(ns)
    return _state_settings(db, ns)


def _address_schema(address: Optional[Address]) -> Optional[AddressSchema]:
    if address is None:
        return None
    return AddressSchema(
        street1=address.street1,
        street2=address.street2,
        city=address.city,
        state=address.state,
        zip=address.zip,
        country=address.country,
    )


@router.get("/profile", response_model=AccountProfileResponse)
def get_account_profile(db: Session = DbSession) -> AccountProfileResponse:
    """Business profile section data (email, names, tax id, addresses)."""
    profile = db.query(BusinessProfile).order_by(BusinessProfile.id).first()
    user = db.query(User).order_by(User.id).first()
    if profile is None or user is None:
        raise HTTPException(status_code=404, detail="Business profile not seeded.")
    return AccountProfileResponse(
        email=user.email,
        first_name=user.first_name,
        last_name=user.last_name,
        business_name=profile.business_name,
        federal_tax_id=profile.federal_tax_id,
        shipping_address=_address_schema(profile.default_ship_from_address),
        billing_address=_address_schema(profile.billing_address),
    )


def _apply_address(existing: Optional[Address], data: UpdateAddressRequest) -> Address:
    """Update an existing address in place, or build a new one."""
    address = existing or Address(city="", state="", zip="")
    address.street1 = data.street1
    address.street2 = data.street2
    address.city = data.city
    address.state = data.state
    address.zip = data.zip
    address.country = data.country
    return address


@router.patch("/profile", response_model=AccountProfileResponse)
def update_account_profile(
    payload: UpdateAccountProfileRequest, db: Session = DbSession
) -> AccountProfileResponse:
    """Persist the Business Profile section (email, names, tax id, addresses)."""
    profile = db.query(BusinessProfile).order_by(BusinessProfile.id).first()
    user = db.query(User).order_by(User.id).first()
    if profile is None or user is None:
        raise HTTPException(status_code=404, detail="Business profile not seeded.")

    # Per-country postal-code format validation applies to the ship-from
    # address only (verified 1:1 against the reference). A blank postal code is
    # accepted; a non-blank value must match the selected country's format.
    ship_addr = payload.shipping_address
    postal_msg = postal_error(
        ship_addr.country, ship_addr.zip, field_label="ship from address"
    )
    if postal_msg is not None:
        raise HTTPException(status_code=422, detail=postal_msg)

    if not _EMAIL_RE.match(payload.email.strip()):
        raise HTTPException(status_code=422, detail="Email is not a valid email address")

    tax_id = (payload.federal_tax_id or "").strip()
    if tax_id and not _FEDERAL_TAX_ID_RE.match(tax_id):
        raise HTTPException(
            status_code=422, detail="Please enter a valid EIN or SSN with dashes."
        )

    # An over-long first/last name overflows the column and blows up the save,
    # so nothing is persisted and the client shows the generic 500 error page
    # (matches the reference). Guard before any mutation to keep the row intact.
    if len(payload.first_name) > _NAME_MAX_LENGTH or len(payload.last_name) > _NAME_MAX_LENGTH:
        raise HTTPException(status_code=500, detail="Internal Server Error")

    user.email = payload.email.strip()
    user.first_name = payload.first_name
    user.last_name = payload.last_name
    profile.business_name = payload.business_name
    profile.federal_tax_id = tax_id or None

    ship = _apply_address(profile.default_ship_from_address, payload.shipping_address)
    bill = _apply_address(profile.billing_address, payload.billing_address)
    db.add_all([ship, bill])
    db.flush()
    profile.default_ship_from_address = ship
    profile.billing_address = bill

    db.commit()
    db.refresh(profile)
    db.refresh(user)

    return AccountProfileResponse(
        email=user.email,
        first_name=user.first_name,
        last_name=user.last_name,
        business_name=profile.business_name,
        federal_tax_id=profile.federal_tax_id,
        shipping_address=_address_schema(profile.default_ship_from_address),
        billing_address=_address_schema(profile.billing_address),
    )


def _require_profile(db: Session) -> BusinessProfile:
    profile = db.query(BusinessProfile).order_by(BusinessProfile.id).first()
    if profile is None:
        raise HTTPException(status_code=404, detail="Business profile not seeded.")
    return profile


@router.get("/notifications", response_model=NotificationPreferencesResponse)
def get_notification_preferences(
    db: Session = DbSession,
) -> NotificationPreferencesResponse:
    """Notification preferences section data."""
    profile = _require_profile(db)
    return NotificationPreferencesResponse(
        due_date_reminders=profile.notify_due_date_reminders,
        linked_account_disconnect=profile.notify_linked_account_disconnect,
    )


@router.patch("/notifications", response_model=NotificationPreferencesResponse)
def update_notification_preferences(
    payload: UpdateNotificationPreferencesRequest, db: Session = DbSession
) -> NotificationPreferencesResponse:
    """Persist the notification preferences (checkbox section)."""
    profile = _require_profile(db)
    profile.notify_due_date_reminders = payload.due_date_reminders
    profile.notify_linked_account_disconnect = payload.linked_account_disconnect
    db.commit()
    db.refresh(profile)
    return NotificationPreferencesResponse(
        due_date_reminders=profile.notify_due_date_reminders,
        linked_account_disconnect=profile.notify_linked_account_disconnect,
    )


def _user_row(u: User) -> AccountUserSchema:
    name = f"{u.first_name} {u.last_name}".strip() or u.email
    # Display status: owners read "Owner"; everyone else reflects their
    # account status — "Active" once they've accepted / are active, otherwise
    # "Invited" (pending invitation).
    if u.role == UserRole.owner:
        status = "Owner"
    elif u.status == UserStatus.active and u.role != UserRole.invited:
        status = "Active"
    else:
        status = "Invited"
    return AccountUserSchema(
        id=u.id, name=name, email=u.email, role=u.role.value, status=status
    )


@router.get("/users", response_model=list[AccountUserSchema])
def list_account_users(db: Session = DbSession) -> list[AccountUserSchema]:
    """Account team members (Users & Roles section)."""
    users = db.query(User).order_by(User.id).all()
    return [_user_row(u) for u in users]


@router.post("/users", response_model=AccountUserSchema, status_code=201)
def invite_account_user(
    payload: InviteUserRequest, db: Session = DbSession
) -> AccountUserSchema:
    """Invite a new team member (Add new user form)."""
    email = payload.email.strip()
    if not _EMAIL_RE.match(email):
        raise HTTPException(
            status_code=422, detail=f"{email} is not a valid email address."
        )
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=422, detail="A user with that email already exists.")

    profile = db.query(BusinessProfile).order_by(BusinessProfile.id).first()
    user = User(
        business_profile_id=profile.id if profile else None,
        first_name=(payload.first_name or "").strip(),
        last_name=(payload.last_name or "").strip(),
        email=email,
        role=UserRole(payload.role),
        status=UserStatus.invited,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return _user_row(user)


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_account_user(user_id: int, db: Session = DbSession) -> Response:
    """Remove a pending invitation. The account owner cannot be removed."""
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")
    if user.role == UserRole.owner:
        raise HTTPException(status_code=422, detail="The account owner can't be removed.")
    db.delete(user)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
