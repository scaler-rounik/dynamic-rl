"""Mail Settings API endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user_id, get_db
from app.models.mail_compose_settings import MailComposeSettings
from app.models.mail_junk_settings import MailJunkSettings
from app.models.mail_message_handling import MailMessageHandling
from app.models.mail_settings import MailSettings
from app.schemas.mail_settings import (
    AllMailSettingsResponse,
    AllMailSettingsUpdate,
    MailComposeSettingsResponse,
    MailComposeSettingsUpdate,
    MailJunkSettingsResponse,
    MailJunkSettingsUpdate,
    MailMessageHandlingResponse,
    MailMessageHandlingUpdate,
    MailSettingsResponse,
    MailSettingsUpdate,
    QuickActions,
)

router = APIRouter(prefix="/settings/mail", tags=["mail-settings"])


# ===== Helper functions to get or create settings =====


def get_or_create_compose_settings(db: Session, user_id: int) -> MailComposeSettings:
    """Get existing compose settings or create with defaults."""
    settings = db.query(MailComposeSettings).filter(MailComposeSettings.user_id == user_id).first()
    if not settings:
        settings = MailComposeSettings(user_id=user_id)
        db.add(settings)
        db.commit()
        db.refresh(settings)
    return settings


def get_or_create_junk_settings(db: Session, user_id: int) -> MailJunkSettings:
    """Get existing junk settings or create with defaults."""
    settings = db.query(MailJunkSettings).filter(MailJunkSettings.user_id == user_id).first()
    if not settings:
        settings = MailJunkSettings(user_id=user_id)
        db.add(settings)
        db.commit()
        db.refresh(settings)
    return settings


def get_or_create_message_handling(db: Session, user_id: int) -> MailMessageHandling:
    """Get existing message handling settings or create with defaults."""
    settings = db.query(MailMessageHandling).filter(MailMessageHandling.user_id == user_id).first()
    if not settings:
        settings = MailMessageHandling(user_id=user_id)
        db.add(settings)
        db.commit()
        db.refresh(settings)
    return settings


def get_or_create_mail_settings(db: Session, user_id: int) -> MailSettings:
    """Get existing mail settings or create with defaults."""
    settings = db.query(MailSettings).filter(MailSettings.user_id == user_id).first()
    if not settings:
        settings = MailSettings(user_id=user_id)
        db.add(settings)
        db.commit()
        db.refresh(settings)
    return settings


# ===== Conversion helpers =====


def compose_to_response(settings: MailComposeSettings) -> MailComposeSettingsResponse:
    """Convert MailComposeSettings model to response schema."""
    return MailComposeSettingsResponse.model_validate(settings)


def junk_to_response(settings: MailJunkSettings) -> MailJunkSettingsResponse:
    """Convert MailJunkSettings model to response schema."""
    return MailJunkSettingsResponse(
        junk_handling=settings.junk_handling,  # type: ignore[arg-type]
        block_attachments=settings.block_attachments,
        trust_contacts=settings.trust_contacts,
        safe_senders=settings.get_safe_senders_list(),
        blocked_senders=settings.get_blocked_senders_list(),
        safe_mailing_lists=settings.get_safe_mailing_lists_list(),
    )


def message_handling_to_response(settings: MailMessageHandling) -> MailMessageHandlingResponse:
    """Convert MailMessageHandling model to response schema."""
    return MailMessageHandlingResponse(
        empty_deleted_items=settings.empty_deleted_items,
        mark_as_read_option=settings.mark_as_read_option,  # type: ignore[arg-type]
        mark_as_read_delay=settings.mark_as_read_delay,
        keep_unread_in_filter=settings.keep_unread_in_filter,
        read_receipt_option=settings.read_receipt_option,  # type: ignore[arg-type]
        show_shopping_links=settings.show_shopping_links,
        confirm_actions=settings.confirm_actions,
        translation_option=settings.translation_option,  # type: ignore[arg-type]
        translate_to_language=settings.translate_to_language,
        excluded_languages=settings.get_excluded_languages_list(),
    )


def mail_settings_to_response(settings: MailSettings) -> MailSettingsResponse:
    """Convert MailSettings model to response schema."""
    return MailSettingsResponse(
        quick_actions=QuickActions(
            moveToFolder=settings.quick_action_move_to_folder,
            markReadUnread=settings.quick_action_mark_read_unread,
            flag=settings.quick_action_flag,
            pin=settings.quick_action_pin,
            archive=settings.quick_action_archive,
            delete=settings.quick_action_delete,
        ),
        swipe_right=settings.swipe_right,  # type: ignore[arg-type]
        swipe_left=settings.swipe_left,  # type: ignore[arg-type]
        show_suggested_replies=settings.show_suggested_replies,
        warn_missing_attachment=settings.warn_missing_attachment,
    )


# ===== Combined endpoint (GET all mail settings) =====


@router.get("", response_model=AllMailSettingsResponse)
def get_all_mail_settings(
    db: Session = Depends(get_db),
) -> AllMailSettingsResponse:
    """Get all mail settings (auto-creates with defaults if not exists)."""
    user_id = get_current_user_id(db)

    compose = get_or_create_compose_settings(db, user_id)
    junk = get_or_create_junk_settings(db, user_id)
    message_handling = get_or_create_message_handling(db, user_id)
    general = get_or_create_mail_settings(db, user_id)

    return AllMailSettingsResponse(
        compose=compose_to_response(compose),
        junk=junk_to_response(junk),
        message_handling=message_handling_to_response(message_handling),
        general=mail_settings_to_response(general),
    )


@router.patch("", response_model=AllMailSettingsResponse)
def update_all_mail_settings(
    payload: AllMailSettingsUpdate,
    db: Session = Depends(get_db),
) -> AllMailSettingsResponse:
    """Update all mail settings at once (partial update)."""
    user_id = get_current_user_id(db)

    # Update compose settings if provided
    compose = get_or_create_compose_settings(db, user_id)
    if payload.compose:
        update_data = payload.compose.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(compose, field, value)

    # Update junk settings if provided
    junk = get_or_create_junk_settings(db, user_id)
    if payload.junk:
        update_data = payload.junk.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            if field == "safe_senders":
                junk.set_safe_senders_list(value)
            elif field == "blocked_senders":
                junk.set_blocked_senders_list(value)
            elif field == "safe_mailing_lists":
                junk.set_safe_mailing_lists_list(value)
            else:
                setattr(junk, field, value)

    # Update message handling settings if provided
    message_handling = get_or_create_message_handling(db, user_id)
    if payload.message_handling:
        update_data = payload.message_handling.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            if field == "excluded_languages":
                message_handling.set_excluded_languages_list(value)
            else:
                setattr(message_handling, field, value)

    # Update general mail settings if provided
    general = get_or_create_mail_settings(db, user_id)
    if payload.general:
        update_data = payload.general.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            if field == "quick_actions" and value:
                general.set_quick_actions(value)
            elif field != "quick_actions":
                setattr(general, field, value)

    db.commit()
    db.refresh(compose)
    db.refresh(junk)
    db.refresh(message_handling)
    db.refresh(general)

    return AllMailSettingsResponse(
        compose=compose_to_response(compose),
        junk=junk_to_response(junk),
        message_handling=message_handling_to_response(message_handling),
        general=mail_settings_to_response(general),
    )


# ===== Individual endpoints for each settings category =====


# --- Compose Settings ---


@router.get("/compose", response_model=MailComposeSettingsResponse)
def get_compose_settings(
    db: Session = Depends(get_db),
) -> MailComposeSettingsResponse:
    """Get mail compose settings."""
    user_id = get_current_user_id(db)
    settings = get_or_create_compose_settings(db, user_id)
    return compose_to_response(settings)


@router.patch("/compose", response_model=MailComposeSettingsResponse)
def update_compose_settings(
    payload: MailComposeSettingsUpdate,
    db: Session = Depends(get_db),
) -> MailComposeSettingsResponse:
    """Update mail compose settings (partial update)."""
    user_id = get_current_user_id(db)
    settings = get_or_create_compose_settings(db, user_id)

    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(settings, field, value)

    db.commit()
    db.refresh(settings)

    return compose_to_response(settings)


# --- Junk Settings ---


@router.get("/junk", response_model=MailJunkSettingsResponse)
def get_junk_settings(
    db: Session = Depends(get_db),
) -> MailJunkSettingsResponse:
    """Get mail junk settings."""
    user_id = get_current_user_id(db)
    settings = get_or_create_junk_settings(db, user_id)
    return junk_to_response(settings)


@router.patch("/junk", response_model=MailJunkSettingsResponse)
def update_junk_settings(
    payload: MailJunkSettingsUpdate,
    db: Session = Depends(get_db),
) -> MailJunkSettingsResponse:
    """Update mail junk settings (partial update)."""
    user_id = get_current_user_id(db)
    settings = get_or_create_junk_settings(db, user_id)

    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        if field == "safe_senders":
            settings.set_safe_senders_list(value)
        elif field == "blocked_senders":
            settings.set_blocked_senders_list(value)
        elif field == "safe_mailing_lists":
            settings.set_safe_mailing_lists_list(value)
        else:
            setattr(settings, field, value)

    db.commit()
    db.refresh(settings)

    return junk_to_response(settings)


# --- Message Handling Settings ---


@router.get("/message-handling", response_model=MailMessageHandlingResponse)
def get_message_handling_settings(
    db: Session = Depends(get_db),
) -> MailMessageHandlingResponse:
    """Get mail message handling settings."""
    user_id = get_current_user_id(db)
    settings = get_or_create_message_handling(db, user_id)
    return message_handling_to_response(settings)


@router.patch("/message-handling", response_model=MailMessageHandlingResponse)
def update_message_handling_settings(
    payload: MailMessageHandlingUpdate,
    db: Session = Depends(get_db),
) -> MailMessageHandlingResponse:
    """Update mail message handling settings (partial update)."""
    user_id = get_current_user_id(db)
    settings = get_or_create_message_handling(db, user_id)

    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        if field == "excluded_languages":
            settings.set_excluded_languages_list(value)
        else:
            setattr(settings, field, value)

    db.commit()
    db.refresh(settings)

    return message_handling_to_response(settings)


# --- General Mail Settings (Quick Actions, Smart Suggestions, Attachments) ---


@router.get("/general", response_model=MailSettingsResponse)
def get_general_mail_settings(
    db: Session = Depends(get_db),
) -> MailSettingsResponse:
    """Get general mail settings (quick actions, smart suggestions, attachments)."""
    user_id = get_current_user_id(db)
    settings = get_or_create_mail_settings(db, user_id)
    return mail_settings_to_response(settings)


@router.patch("/general", response_model=MailSettingsResponse)
def update_general_mail_settings(
    payload: MailSettingsUpdate,
    db: Session = Depends(get_db),
) -> MailSettingsResponse:
    """Update general mail settings (partial update)."""
    user_id = get_current_user_id(db)
    settings = get_or_create_mail_settings(db, user_id)

    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        if field == "quick_actions" and value:
            settings.set_quick_actions(value)
        elif field != "quick_actions":
            setattr(settings, field, value)

    db.commit()
    db.refresh(settings)

    return mail_settings_to_response(settings)
