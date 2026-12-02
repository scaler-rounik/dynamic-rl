"""Pydantic schemas for Mail Settings API."""

from typing import Literal

from pydantic import BaseModel, Field


# ===== Mail Compose Settings =====


class MailComposeSettingsResponse(BaseModel):
    """Schema for mail compose settings response."""

    always_show_bcc: bool
    always_show_from: bool
    compose_format: Literal["HTML", "Plain text"]
    selected_font: str
    selected_font_size: str
    is_bold: bool
    is_italic: bool
    is_underline: bool
    font_color: str
    paste_from_emails: Literal["Keep source formatting", "Merge formatting", "Keep text only"]
    paste_from_other_apps: Literal["Keep source formatting", "Merge formatting", "Keep text only"]
    reply_option: Literal["Reply", "ReplyAll"]
    preview_links_in_email: bool
    undo_send_seconds: int
    use_commas_as_separators: bool
    show_joyful_animations: bool
    edge_autofill_enabled: bool

    class Config:
        from_attributes = True


class MailComposeSettingsUpdate(BaseModel):
    """Schema for updating mail compose settings (all fields optional)."""

    always_show_bcc: bool | None = None
    always_show_from: bool | None = None
    compose_format: Literal["HTML", "Plain text"] | None = None
    selected_font: str | None = Field(default=None, max_length=100)
    selected_font_size: str | None = Field(default=None, max_length=10)
    is_bold: bool | None = None
    is_italic: bool | None = None
    is_underline: bool | None = None
    font_color: str | None = Field(default=None, max_length=20)
    paste_from_emails: Literal["Keep source formatting", "Merge formatting", "Keep text only"] | None = None
    paste_from_other_apps: Literal["Keep source formatting", "Merge formatting", "Keep text only"] | None = None
    reply_option: Literal["Reply", "ReplyAll"] | None = None
    preview_links_in_email: bool | None = None
    undo_send_seconds: int | None = Field(default=None, ge=0, le=30)
    use_commas_as_separators: bool | None = None
    show_joyful_animations: bool | None = None
    edge_autofill_enabled: bool | None = None


# ===== Mail Junk Settings =====


class MailJunkSettingsResponse(BaseModel):
    """Schema for mail junk settings response."""

    junk_handling: Literal["Standard", "Strict"]
    block_attachments: bool
    trust_contacts: bool
    safe_senders: list[str]
    blocked_senders: list[str]
    safe_mailing_lists: list[str]

    class Config:
        from_attributes = True


class MailJunkSettingsUpdate(BaseModel):
    """Schema for updating mail junk settings (all fields optional)."""

    junk_handling: Literal["Standard", "Strict"] | None = None
    block_attachments: bool | None = None
    trust_contacts: bool | None = None
    safe_senders: list[str] | None = None
    blocked_senders: list[str] | None = None
    safe_mailing_lists: list[str] | None = None


# ===== Mail Message Handling =====


class MailMessageHandlingResponse(BaseModel):
    """Schema for mail message handling response."""

    empty_deleted_items: bool
    mark_as_read_option: Literal["Instant", "Delayed", "OnSelectionChange", "Never"]
    mark_as_read_delay: int
    keep_unread_in_filter: bool
    read_receipt_option: Literal["DoNotAutomaticallySend", "AlwaysSend", "NeverSend"]
    show_shopping_links: bool
    confirm_actions: bool
    translation_option: Literal["Automatic", "Suggest", "Never"]
    translate_to_language: str
    excluded_languages: list[str]

    class Config:
        from_attributes = True


class MailMessageHandlingUpdate(BaseModel):
    """Schema for updating mail message handling (all fields optional)."""

    empty_deleted_items: bool | None = None
    mark_as_read_option: Literal["Instant", "Delayed", "OnSelectionChange", "Never"] | None = None
    mark_as_read_delay: int | None = Field(default=None, ge=1, le=30)
    keep_unread_in_filter: bool | None = None
    read_receipt_option: Literal["DoNotAutomaticallySend", "AlwaysSend", "NeverSend"] | None = None
    show_shopping_links: bool | None = None
    confirm_actions: bool | None = None
    translation_option: Literal["Automatic", "Suggest", "Never"] | None = None
    translate_to_language: str | None = Field(default=None, max_length=50)
    excluded_languages: list[str] | None = None


# ===== Mail Settings (Quick Actions, Smart Suggestions, Attachments) =====


class QuickActions(BaseModel):
    """Schema for quick actions configuration."""

    moveToFolder: bool = False
    markReadUnread: bool = True
    flag: bool = True
    pin: bool = True
    archive: bool = False
    delete: bool = True


class MailSettingsResponse(BaseModel):
    """Schema for general mail settings response."""

    quick_actions: QuickActions
    swipe_right: Literal["delete", "archive", "markReadUnread", "flag", "pin", "none"]
    swipe_left: Literal["delete", "archive", "markReadUnread", "flag", "pin", "none"]
    show_suggested_replies: bool
    warn_missing_attachment: bool

    class Config:
        from_attributes = True


class MailSettingsUpdate(BaseModel):
    """Schema for updating general mail settings (all fields optional)."""

    quick_actions: QuickActions | None = None
    swipe_right: Literal["delete", "archive", "markReadUnread", "flag", "pin", "none"] | None = None
    swipe_left: Literal["delete", "archive", "markReadUnread", "flag", "pin", "none"] | None = None
    show_suggested_replies: bool | None = None
    warn_missing_attachment: bool | None = None


# ===== Combined Mail Settings Response =====


class AllMailSettingsResponse(BaseModel):
    """Schema for combined mail settings response."""

    compose: MailComposeSettingsResponse
    junk: MailJunkSettingsResponse
    message_handling: MailMessageHandlingResponse
    general: MailSettingsResponse


class AllMailSettingsUpdate(BaseModel):
    """Schema for updating all mail settings at once (all fields optional)."""

    compose: MailComposeSettingsUpdate | None = None
    junk: MailJunkSettingsUpdate | None = None
    message_handling: MailMessageHandlingUpdate | None = None
    general: MailSettingsUpdate | None = None
