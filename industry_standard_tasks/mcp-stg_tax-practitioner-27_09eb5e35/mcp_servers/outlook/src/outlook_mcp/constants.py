"""Option lists of the web UI, copied from the frontend so the tools offer exactly what it offers.

Sources (``frontend/app/components``): ``SettingsModal/GeneralLanguageTime.tsx`` (languages, date
and time formats), ``SettingsModal/MailComposeReply.tsx`` (fonts, sizes, text colours, paste
options), ``SettingsModal/MailCustomizeActions.tsx`` (quick and swipe actions),
``SettingsModal/MailMessageHandling.tsx``, ``SettingsModal/MailJunkEmail.tsx`` (entry format),
``SettingsModal/MailRules.tsx`` (rule conditions and actions), ``Categories/categorySwatches.ts``
(category colours) and ``FolderPane/FolderContextMenu.tsx`` (folder colours).
"""

from __future__ import annotations

import re

# --- General > Language and time
LANGUAGES: list[tuple[str, str]] = [
    ('af-NA', 'Afrikaans (Namibië)'),
    ('af-ZA', 'Afrikaans (Suid-Afrika)'),
    ('az-Latn-AZ', 'azərbaycan (Azərbaycan)'),
    ('bs-Latn-BA', 'bosanski (Bosna i Hercegovina)'),
    ('ca-ES', 'català (català)'),
    ('cs-CZ', 'čeština (Česko)'),
    ('da-DK', 'dansk (Danmark)'),
    ('de-DE', 'Deutsch (Deutschland)'),
    ('de-AT', 'Deutsch (Österreich)'),
    ('de-CH', 'Deutsch (Schweiz)'),
    ('et-EE', 'eesti (Eesti)'),
    ('en-AU', 'English (Australia)'),
    ('en-CA', 'English (Canada)'),
    ('en-IN', 'English (India)'),
    ('en-IE', 'English (Ireland)'),
    ('en-NZ', 'English (New Zealand)'),
    ('en-SG', 'English (Singapore)'),
    ('en-ZA', 'English (South Africa)'),
    ('en-GB', 'English (United Kingdom)'),
    ('en-US', 'English (United States)'),
    ('es-AR', 'español (Argentina)'),
    ('es-ES', 'español (España, alfabetización internacional)'),
    ('es-MX', 'español (México)'),
    ('es-US', 'español (Estados Unidos)'),
    ('fi-FI', 'suomi (Suomi)'),
    ('fr-BE', 'français (Belgique)'),
    ('fr-CA', 'français (Canada)'),
    ('fr-FR', 'français (France)'),
    ('fr-CH', 'français (Suisse)'),
    ('hr-HR', 'hrvatski (Hrvatska)'),
    ('hu-HU', 'magyar (Magyarország)'),
    ('id-ID', 'Indonesia (Indonesia)'),
    ('it-IT', 'italiano (Italia)'),
    ('ja-JP', '日本語 (日本)'),
    ('ko-KR', '한국어(대한민국)'),
    ('lt-LT', 'lietuvių (Lietuva)'),
    ('lv-LV', 'latviešu (Latvija)'),
    ('ms-MY', 'Melayu (Malaysia)'),
    ('nb-NO', 'norsk bokmål (Norge)'),
    ('nl-BE', 'Nederlands (België)'),
    ('nl-NL', 'Nederlands (Nederland)'),
    ('pl-PL', 'polski (Polska)'),
    ('pt-BR', 'português (Brasil)'),
    ('pt-PT', 'português (Portugal)'),
    ('ro-RO', 'română (România)'),
    ('ru-RU', 'русский (Россия)'),
    ('sk-SK', 'slovenčina (Slovensko)'),
    ('sl-SI', 'slovenščina (Slovenija)'),
    ('sv-SE', 'svenska (Sverige)'),
    ('th-TH', 'ไทย (ไทย)'),
    ('tr-TR', 'Türkçe (Türkiye)'),
    ('uk-UA', 'українська (Україна)'),
    ('vi-VN', 'Tiếng Việt (Việt Nam)'),
    ('zh-CN', '中文(中国)'),
    ('zh-TW', '中文(台灣)'),
    ('zh-HK', '中文(香港特別行政區)'),
]
DATE_FORMATS: list[tuple[str, str]] = [
    ('yyyy-MM-dd', '2026-09-01'),
    ('M/d/yyyy', '9/1/2026'),
    ('M/d/yy', '9/1/26'),
    ('dd-MMM-yy', '01-Sep-26'),
    ('yy/MM/dd', '26/09/01'),
    ('MM/dd/yy', '09/01/26'),
    ('MM/dd/yyyy', '09/01/2026'),
]
TIME_FORMATS: list[tuple[str, str]] = [
    ('HH:mm', '01:01 - 23:59'),
    ('H:mm', '1:01 - 23:59'),
    ('h:mm tt', '1:01 AM - 11:59 PM'),
    ('hh:mm tt', '01:01 AM - 11:59 PM'),
]

# --- General > Search
SEARCH_SCOPES: dict[int, str] = {
    0: "All folders when searching from the inbox",
    1: "All folders",
    2: "Current folder",
}

# --- Mail > Compose and reply
FONTS: list[str] = [
    'Aptos', 'Aptos Display', 'Aptos Mono', 'Aptos Narrow',
    'Aptos Serif', 'Arial', 'Arial Black', 'Calibri',
    'Calibri Light', 'Cambria', 'Candara', 'Century Gothic',
    'Comic Sans MS', 'Consolas', 'Constantia', 'Corbel',
    'Courier New', 'Franklin Gothic Book', 'Franklin Gothic Demi', 'Franklin Gothic Medium',
    'Garamond', 'Georgia', 'Impact', 'Lucida Console',
    'Lucida Handwriting', 'Lucida Sans Unicode', 'Palatino Linotype', 'Segoe UI',
    'Sitka Banner', 'Sitka Display', 'Sitka Heading', 'Sitka Small',
    'Sitka Subheading', 'Sitka Text', 'Tahoma', 'Times',
    'Times New Roman', 'Trebuchet MS', 'TW Cen MT', 'TW Cen MT Condensed',
    'Verdana', 'DengXian', 'FangSong', 'KaiTi',
    'Microsoft JhengHei', 'Microsoft YaHei', 'SimHei', 'SimSun',
    'Yu Gothic', 'Meiryo', 'MS Gothic', 'MS Mincho',
    'Batang', 'Dotum', 'Gulim', 'Malgun Gothic',
]
FONT_SIZES: list[str] = ["8", "9", "10", "11", "12", "14", "16", "18", "20", "22", "24", "26", "28", "36", "48", "72"]
FONT_COLORS: list[tuple[str, str]] = [
    ('Light blue', '#51a7f9'),
    ('Light green', '#6fc040'),
    ('Light yellow', '#f5d427'),
    ('Light orange', '#f3901d'),
    ('Light red', '#ed5c57'),
    ('Light purple', '#b36ae2'),
    ('Blue', '#0c64c0'),
    ('Green', '#0c882a'),
    ('Yellow', '#dcbe22'),
    ('Orange', '#de6a19'),
    ('Red', '#c82613'),
    ('Purple', '#763e9b'),
    ('Dark blue', '#174e86'),
    ('Dark green', '#0f5c1a'),
    ('Dark yellow', '#c3971d'),
    ('Dark orange', '#be5b17'),
    ('Dark red', '#861106'),
    ('Dark purple', '#5e327c'),
    ('Darker blue', '#002451'),
    ('Darker green', '#06400c'),
    ('Darker yellow', '#a37519'),
    ('Darker orange', '#934511'),
    ('Darker red', '#570606'),
    ('Darker purple', '#3b204d'),
    ('White', '#ffffff'),
    ('Light gray', '#cccccc'),
    ('Gray', '#999999'),
    ('Dark gray', '#666666'),
    ('Darker gray', '#333333'),
    ('Black', '#000000'),
]
PASTE_OPTIONS: list[str] = ["Keep source formatting", "Merge formatting", "Keep text only"]
REPLY_OPTIONS: dict[str, str] = {"reply": "Reply", "reply_all": "ReplyAll"}
UNDO_SEND_SECONDS: list[int] = [0, 5, 10, 15, 20, 25, 30]
COMPOSE_TOGGLES: dict[str, str] = {
    "preview_links_in_email": "Preview links in email",
    "use_commas_as_separators": "Use commas to separate multiple recipients",
    "show_joyful_animations": "Show joyful animations",
    "edge_autofill_enabled": "Edge autofill",
}

# --- Mail > Junk email
JUNK_LEVELS: list[str] = ["Standard", "Strict"]
JUNK_TOGGLES: dict[str, str] = {
    "block_attachments": "Block attachments, pictures, and links from anyone not in my Safe senders and domains list",
    "trust_contacts": "Trust email from my contacts",
}
JUNK_LISTS: dict[str, str] = {
    "safe_senders": "Safe senders and domains",
    "blocked_senders": "Blocked senders and domains",
    "safe_mailing_lists": "Safe mailing lists",
}
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
DOMAIN_RE = re.compile(r"^(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,}$")

# --- Mail > Message handling
MARK_AS_READ_OPTIONS: dict[str, str] = {
    "Instant": "Mark displayed items as read as soon as they're selected",
    "Delayed": "Mark displayed items as read after N seconds (mark_as_read_delay, 1-30)",
    "OnSelectionChange": "Mark displayed items as read when the selection changes",
    "Never": "Don't automatically mark items as read",
}
READ_RECEIPT_OPTIONS: dict[str, str] = {
    "DoNotAutomaticallySend": "Ask me before sending a response",
    "AlwaysSend": "Always send a response",
    "NeverSend": "Never send a response",
}
TRANSLATION_OPTIONS: list[str] = ["Automatic", "Suggest", "Never"]
MESSAGE_HANDLING_TOGGLES: dict[str, str] = {
    "empty_deleted_items": "Empty my Deleted Items folder when I sign out",
    "keep_unread_in_filter": "Keep items that are filtered as unread when I move away from them",
    "show_shopping_links": "Show shopping links in email",
    "confirm_actions": "Ask me for confirmation before I delete or archive a message",
}

# --- Mail > Customize actions, Smart suggestions
QUICK_ACTIONS: dict[str, str] = {
    "move_to_folder": "moveToFolder",
    "mark_read_unread": "markReadUnread",
    "flag": "flag",
    "pin": "pin",
    "archive": "archive",
    "delete": "delete",
}
QUICK_ACTION_LABELS: dict[str, str] = {
    "move_to_folder": "Move to a folder",
    "mark_read_unread": "Mark as read or unread",
    "flag": "Flag",
    "pin": "Pin",
    "archive": "Archive",
    "delete": "Delete",
}
SWIPE_ACTIONS: dict[str, str] = {
    "delete": "Delete",
    "archive": "Archive",
    "markReadUnread": "Mark as read or unread",
    "flag": "Flag",
    "pin": "Pin",
    "none": "None",
}

# --- Categories (categorySwatches.ts): the stored colour is the swatch's stroke hex.
CATEGORY_COLORS: list[tuple[str, str]] = [
    ("Dark red", "#AC4F5E"), ("Cranberry", "#DC626D"), ("Dark orange", "#E9835E"), ("Bronze", "#CA8057"),
    ("Peach", "#FFBA66"), ("Marigold", "#F2C661"), ("Gold", "#DAC157"), ("Dark brown", "#946B5C"),
    ("Lime", "#A4CC6C"), ("Forest", "#85B44C"), ("Light green", "#5EC75A"), ("Dark green", "#4DA64D"),
    ("Light teal", "#58D3DB"), ("Dark teal", "#41A3A3"), ("Steel", "#4496A9"), ("Sky blue", "#63D7F7"),
    ("Dark blue", "#4178A3"), ("Lavender", "#A79CF1"), ("Dark purple", "#7E5CA7"), ("Pink", "#EF85C8"),
    ("Plum", "#AD4589"), ("Beige", "#AFABAA"), ("Mink", "#9E9B99"), ("Silver", "#B3BFC2"),
    ("Charcoal", "#888888"), ("None", "#d1d1d1"),
]

# --- Folder pane > Change colour (FolderContextMenu.tsx): 15 swatches plus "Automatic" (no colour).
FOLDER_COLORS: list[tuple[str, str]] = [
    ("Red", "#D06B64"), ("Orange", "#F5A45D"), ("Yellow", "#F2C661"), ("Brown", "#CA8057"), ("Lime", "#A4CC6C"),
    ("Green", "#4DA64D"), ("Teal", "#58D3DB"), ("Dark teal", "#41A3A3"), ("Light blue", "#7DB8E8"),
    ("Dark blue", "#4178A3"), ("Lavender", "#A79CF1"), ("Purple", "#7E5CA7"), ("Pink", "#EF85C8"),
    ("Magenta", "#AD4589"), ("Gray", "#B3BFC2"),
]

# --- Settings > Mail > Rules (MailRules.tsx)
RULE_CONDITION_GROUPS: list[tuple[str, list[str]]] = [
    ("People", ["From", "To", "Emails received for others"]),
    ("My name is", ["I'm on the To line", "I'm on the Cc line", "I'm on the To or Cc line", "I'm not on the To line",
                    "I'm the only recipient"]),
    ("Subject", ["Subject includes", "Subject or body includes"]),
    ("Keywords", ["Message body includes", "Sender address includes", "Recipient address includes",
                  "Message header includes"]),
    ("Marked with", ["Importance", "Sensitivity"]),
    ("Message includes", ["Flag", "Type", "Has attachment"]),
    ("Message size", ["At least", "At most"]),
    ("Received", ["Before", "After"]),
    ("All messages", ["Apply to all messages"]),
]
# Shown greyed out in the rule editor's condition list: they cannot be picked.
RULE_DISABLED_GROUPS = {"Keywords", "Message size", "Received", "All messages"}
RULE_DISABLED_OPTIONS = {"Type", "Sensitivity"}
RULE_TEXT_GROUPS = {"People", "Subject"}  # the condition shows a text box (People: an email address)
RULE_FLAG_VALUES = ["Any", "Call", "Do not forward", "Follow up", "Forward", "For your information",
                    "No response necessary", "Mark as read", "Reply", "Reply to all", "Review"]
RULE_IMPORTANCE_VALUES = ["High", "Normal", "Low"]
RULE_ACTION_GROUPS: list[tuple[str, list[str]]] = [
    ("Organize", ["Move to", "Copy to", "Delete", "Pin to top"]),
    ("Mark message", ["Mark as read", "Mark as Junk", "Mark with importance", "Categorize"]),
    ("Route", ["Forward to", "Forward as attachment", "Redirect to"]),
]
RULE_FOLDER_ACTIONS = {"Move to", "Copy to", "Delete"}  # the action shows the folder picker
RULE_ROUTE_ACTIONS = {"Forward to", "Forward as attachment", "Redirect to"}  # the action shows an address box
RULE_SYSTEM_FOLDERS = ["Inbox", "Archive", "Deleted Items", "Drafts", "Sent Items", "Junk Email"]
RULE_RECIPIENT_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
RULE_TEXT_LIMIT = 300  # name + every typed value of a rule, as the editor counts it

# --- Compose
IMPORTANCE = ["low", "normal", "high"]
COMPOSE_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")  # isValidEmail() of the composer
# backend/app/api/attachments.py: what the app accepts as an attachment
ATTACHMENT_MIME_TYPES = {
    "application/pdf", "image/jpeg", "image/jpg", "image/png", "image/gif", "image/webp", "image/bmp",
    "application/msword", "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.ms-excel", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.ms-powerpoint", "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "text/plain", "text/csv",
}
ATTACHMENT_MAX_BYTES = 10 * 1024 * 1024
