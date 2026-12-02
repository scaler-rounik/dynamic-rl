"""Load the WhatsApp Business seed from app/seed_data/whatsapp.json.

Seeds the entire domain in one pass — owner, business profile, preferences,
labels, quick replies, auto-replies, products, collections, contacts, chats
(individual/group/channel), messages, reactions, channel-post stats,
statuses, and broadcast lists. Idempotent: existing rows are deleted and
re-inserted so re-running mirrors the JSON exactly.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional

from app.config import get_settings
from app.models import (
    AutoReply,
    BroadcastList,
    BroadcastListMember,
    BusinessProfile,
    ChannelInfo,
    ChannelPost,
    Chat,
    ChatLabel,
    Collection,
    CollectionProduct,
    Community,
    CommunityAdmin,
    CommunityGroup,
    CommunityMember,
    Contact,
    GroupInfo,
    GroupMember,
    InteractiveMessage,
    Label,
    Message,
    MessageEvent,
    MessageMedia,
    MessagePoll,
    MessageReaction,
    MessageText,
    PollOption,
    PollVote,
    Product,
    QuickReply,
    Status,
    StatusView,
    User,
    UserPreferences,
)
from scripts.seed_demo_statuses import seed_demo_statuses

SEED_FILE = Path(__file__).resolve().parents[2] / "app" / "seed_data" / "whatsapp_retail.json"
# Auto-generated bulk contacts (see scripts/seeds/generate_random_contacts.py).
# Optional: merged into the curated contacts when present.
RANDOM_CONTACTS_FILE = (
    Path(__file__).resolve().parents[2] / "app" / "seed_data" / "random_contacts.json"
)
# Discoverable channels for the "Find channels" directory (Explore channels).
CHANNEL_DIRECTORY_FILE = (
    Path(__file__).resolve().parents[2] / "app" / "seed_data" / "channel_directory.json"
)

# Status enum mapping (mirrors MessageStatus in SCHEMA.md §6.2)
_STATUS = {
    "ERROR": 0,
    "PENDING": 1,
    "SERVER_ACK": 2,
    "DELIVERY_ACK": 3,
    "READ": 4,
    "PLAYED": 5,
}


def _now() -> datetime:
    return datetime.utcnow()


def _delta(spec: dict[str, Any]) -> Optional[datetime]:
    """Resolve any *_ago / *_from_now offset on `spec` to an absolute datetime."""
    if "minutes_ago" in spec:
        return _now() - timedelta(minutes=float(spec["minutes_ago"]))
    if "hours_ago" in spec:
        return _now() - timedelta(hours=float(spec["hours_ago"]))
    if "days_ago" in spec:
        return _now() - timedelta(days=float(spec["days_ago"]))
    if "minutes_from_now" in spec:
        return _now() + timedelta(minutes=float(spec["minutes_from_now"]))
    if "hours_from_now" in spec:
        return _now() + timedelta(hours=float(spec["hours_from_now"]))
    if "days_from_now" in spec:
        return _now() + timedelta(days=float(spec["days_from_now"]))
    return None


def _muted_until(days: Optional[float]) -> Optional[datetime]:
    if days is None:
        return None
    return _now() + timedelta(days=float(days))


_PIN_DURATIONS: dict[str, timedelta] = {
    "24h": timedelta(hours=24),
    "7d": timedelta(days=7),
    "30d": timedelta(days=30),
}


def _apply_pin(msg: Message, ts: datetime, spec: Any) -> None:
    """Mark a seeded message as pinned to the conversation header.

    `spec` accepts either a truthy bool (anchors the pin to the message's own
    timestamp with the default 7-day window) or a dict carrying an optional
    `duration` ("24h" | "7d" | "30d") and an optional *_ago / *_from_now offset
    that overrides when the pin was created. `pin_expires_at` is always pushed
    into the future so seeded pins stay live in the pinned bar."""
    if not spec:
        return
    duration = "7d"
    pinned_at = ts
    if isinstance(spec, dict):
        duration = spec.get("duration", "7d")
        pinned_at = _delta(spec) or ts
    msg.pinned_at = pinned_at
    msg.pin_expires_at = _now() + _PIN_DURATIONS.get(duration, timedelta(days=7))


def _truncate_preview(text: str, *, limit: int = 200) -> str:
    text = text.replace("\n", " ").strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


def seed_whatsapp(db) -> None:
    print("  → Seeding WhatsApp domain...")

    if not SEED_FILE.exists():
        print(f"    ⚠ Seed file missing at {SEED_FILE} — skipping")
        return

    data = json.loads(SEED_FILE.read_text(encoding="utf-8"))
    owner_data = data["owner"]
    owner_id = get_settings().current_user_id

    _seed_owner(db, owner_id, owner_data)
    _seed_preferences(db, owner_id, data.get("preferences", {}))
    _seed_labels(db, owner_id, data.get("labels", []))
    _seed_quick_replies(db, owner_id, data.get("quick_replies", []))
    _seed_auto_replies(db, owner_id, data.get("auto_replies", []))
    products = _seed_products(db, owner_id, data.get("products", []))
    _seed_collections(db, owner_id, data.get("collections", []), products)
    contacts = list(data.get("contacts", [])) + _load_random_contacts()
    contact_ids = _seed_contacts(db, owner_id, contacts)
    chat_ids = _seed_chats(db, owner_id, data.get("chats", []), contact_ids)
    _seed_channel_directory(db, owner_id)
    _seed_statuses(db, owner_id, data.get("statuses", []), contact_ids)
    # Promote a handful of contacts into status authors so the Status panel shows
    # populated Recent/Viewed/Hidden sections on every (re)seed.
    seed_demo_statuses(db, owner_id)
    _seed_broadcast_lists(db, owner_id, data.get("broadcast_lists", []), chat_ids)
    _seed_communities(db, owner_id, data.get("communities", []), chat_ids)

    db.flush()
    print("    ✓ WhatsApp seed loaded")


# ─────────────────────────────────────────────────────────────────────────────
# Owner + Business profile + Preferences
# ─────────────────────────────────────────────────────────────────────────────


def _seed_owner(db, owner_id: str, o: dict[str, Any]) -> None:
    db.query(BusinessProfile).filter(BusinessProfile.user_id == owner_id).delete()
    db.query(UserPreferences).filter(UserPreferences.user_id == owner_id).delete()
    existing = db.query(User).filter(User.id == owner_id).first()
    if existing is not None:
        db.delete(existing)
        db.flush()

    db.add(
        User(
            id=owner_id,
            jid=o["jid"],
            phone_e164=o.get("phone_e164"),
            push_name=o.get("push_name"),
            about=o.get("about"),
            profile_picture_url=o.get("profile_picture_url"),
            is_business=bool(o.get("is_business", False)),
            verified_name=o.get("verified_name"),
            is_verified=bool(o.get("is_verified", False)),
        )
    )
    db.flush()

    bp = o.get("business_profile") or {}
    if bp:
        db.add(
            BusinessProfile(
                user_id=owner_id,
                vertical=bp.get("vertical", "UNDEFINED"),
                categories=bp.get("categories", []),
                description=bp.get("description"),
                email=bp.get("email"),
                websites=bp.get("websites", []),
                street=bp.get("street"),
                city=bp.get("city"),
                state=bp.get("state"),
                postal_code=bp.get("postal_code"),
                country=bp.get("country"),
                latitude=bp.get("latitude"),
                longitude=bp.get("longitude"),
                hours_mode=bp.get("hours_mode", "always_open"),
                hours_schedule=bp.get("hours_schedule", {}),
                timezone=bp.get("timezone", "UTC"),
                is_official_business_account=bool(
                    bp.get("is_official_business_account", False)
                ),
                legal_name=bp.get("legal_name"),
                customer_care_phone=bp.get("customer_care_phone"),
                customer_care_email=bp.get("customer_care_email"),
                grievance_officer_name=bp.get("grievance_officer_name"),
                grievance_officer_email=bp.get("grievance_officer_email"),
                business_type=bp.get("business_type"),
                customer_care_landline=bp.get("customer_care_landline"),
                grievance_officer_phone=bp.get("grievance_officer_phone"),
                grievance_officer_landline=bp.get("grievance_officer_landline"),
            )
        )


def _seed_preferences(db, owner_id: str, p: dict[str, Any]) -> None:
    db.add(
        UserPreferences(
            user_id=owner_id,
            theme=p.get("theme", "system"),
            wallpaper_url=p.get("wallpaper_url"),
            enter_to_send=bool(p.get("enter_to_send", True)),
            media_autodownload_photos=bool(p.get("media_autodownload_photos", True)),
            media_autodownload_videos=bool(p.get("media_autodownload_videos", False)),
            media_autodownload_audio=bool(p.get("media_autodownload_audio", True)),
            media_autodownload_documents=bool(p.get("media_autodownload_documents", False)),
            notif_messages_show=bool(p.get("notif_messages_show", False)),
            notif_messages_reactions=bool(p.get("notif_messages_reactions", False)),
            notif_messages_sound=bool(p.get("notif_messages_sound", True)),
            notif_groups_show=bool(p.get("notif_groups_show", False)),
            notif_groups_reactions=bool(p.get("notif_groups_reactions", False)),
            notif_groups_sound=bool(p.get("notif_groups_sound", True)),
            notif_status_show=bool(p.get("notif_status_show", False)),
            notif_status_reactions=bool(p.get("notif_status_reactions", False)),
            notif_status_sound=bool(p.get("notif_status_sound", True)),
            notif_show_previews=bool(p.get("notif_show_previews", True)),
            notif_outgoing_sounds=bool(p.get("notif_outgoing_sounds", False)),
            notif_background_sync=bool(p.get("notif_background_sync", False)),
            privacy_last_seen=p.get("privacy_last_seen", "everyone"),
            privacy_profile_photo=p.get("privacy_profile_photo", "everyone"),
            privacy_about=p.get("privacy_about", "everyone"),
            privacy_status=p.get("privacy_status", "contacts"),
            privacy_groups=p.get("privacy_groups", "everyone"),
            read_receipts_enabled=bool(p.get("read_receipts_enabled", True)),
            two_step_pin_set=bool(p.get("two_step_pin_set", False)),
        )
    )


def _seed_labels(db, owner_id: str, items: list[dict[str, Any]]) -> None:
    db.query(Label).filter(Label.owner_user_id == owner_id).delete()
    for l in items:
        db.add(
            Label(
                id=l["id"],
                owner_user_id=owner_id,
                name=l["name"],
                color=int(l.get("color", 0)),
                dot_color=l.get("dot_color", "#90a841"),
                position=int(l.get("order", l.get("position", 0))),
                is_predefined=bool(l.get("is_predefined", False)),
            )
        )


def _seed_quick_replies(db, owner_id: str, items: list[dict[str, Any]]) -> None:
    db.query(QuickReply).filter(QuickReply.owner_user_id == owner_id).delete()
    for q in items:
        db.add(
            QuickReply(
                id=q["id"],
                owner_user_id=owner_id,
                shortcut=q["shortcut"],
                message_text=q["message_text"],
                media_attachment_url=q.get("media_attachment_url"),
                keyword_tags=q.get("keyword_tags", []),
            )
        )


def _seed_auto_replies(db, owner_id: str, items: list[dict[str, Any]]) -> None:
    db.query(AutoReply).filter(AutoReply.owner_user_id == owner_id).delete()
    for a in items:
        db.add(
            AutoReply(
                id=a["id"],
                owner_user_id=owner_id,
                type=a["type"],
                is_enabled=bool(a.get("is_enabled", False)),
                message_text=a["message_text"],
                schedule=a.get("schedule", "always"),
                custom_schedule=a.get("custom_schedule"),
                recipients=a.get("recipients", "everyone"),
                recipient_chat_ids=a.get("recipient_chat_ids", []),
            )
        )


def _seed_products(db, owner_id: str, items: list[dict[str, Any]]) -> dict[str, str]:
    db.query(Product).filter(Product.owner_user_id == owner_id).delete()
    result: dict[str, str] = {}
    for p in items:
        db.add(
            Product(
                id=p["id"],
                owner_user_id=owner_id,
                retailer_id=p["retailer_id"],
                name=p["name"],
                description=p.get("description"),
                price=int(p.get("price", 0)),
                sale_price=p.get("sale_price"),
                currency=p["currency"],
                image_urls=p.get("image_urls", []),
                availability=p.get("availability", "in stock"),
                condition=p.get("condition", "new"),
                visibility=p.get("visibility", "published"),
                link=p.get("link"),
                category=p.get("category"),
                brand=p.get("brand"),
                country_of_origin=p.get("country_of_origin"),
            )
        )
        result[p["id"]] = p["id"]
    return result


def _seed_collections(
    db, owner_id: str, items: list[dict[str, Any]], product_ids: dict[str, str]
) -> None:
    db.query(Collection).filter(Collection.owner_user_id == owner_id).delete()
    for c in items:
        db.add(Collection(id=c["id"], owner_user_id=owner_id, name=c["name"]))
        db.flush()
        for pid in c.get("product_ids", []):
            if pid in product_ids:
                db.add(CollectionProduct(collection_id=c["id"], product_id=pid))


def _load_random_contacts() -> list[dict[str, Any]]:
    """Load the optional bulk contacts generated from randomuser.me (offline)."""
    if not RANDOM_CONTACTS_FILE.exists():
        return []
    extra = json.loads(RANDOM_CONTACTS_FILE.read_text(encoding="utf-8"))
    print(f"    → Merging {len(extra)} generated contacts")
    return extra


def _seed_contacts(
    db, owner_id: str, items: list[dict[str, Any]]
) -> dict[str, str]:
    db.query(Contact).filter(Contact.owner_user_id == owner_id).delete()
    result: dict[str, str] = {}
    for c in items:
        db.add(
            Contact(
                id=c["id"],
                owner_user_id=owner_id,
                jid=c["jid"],
                phone_e164=c.get("phone_e164"),
                saved_name=c.get("saved_name"),
                push_name=c.get("push_name"),
                about=c.get("about"),
                profile_picture_url=c.get("profile_picture_url"),
                is_business=bool(c.get("is_business", False)),
                is_verified=bool(c.get("is_verified", False)),
                is_blocked=bool(c.get("is_blocked", False)),
                is_my_contact=bool(c.get("is_my_contact", False)),
                is_wa_contact=bool(c.get("is_wa_contact", True)),
                sync_state=c.get("sync_state", "unknown"),
            )
        )
        result[c["id"]] = c["id"]
    return result


# ─────────────────────────────────────────────────────────────────────────────
# Chats + messages
# ─────────────────────────────────────────────────────────────────────────────


def _seed_chats(
    db, owner_id: str, items: list[dict[str, Any]], contact_ids: dict[str, str]
) -> dict[str, str]:
    # Delete owner's chats first (cascades to messages, group_info, channel_info, chat_labels, etc.)
    db.query(Chat).filter(Chat.owner_user_id == owner_id).delete()
    db.flush()

    result: dict[str, str] = {}
    for c in items:
        contact_id = contact_ids.get(c.get("contact_id")) if c.get("contact_id") else None
        last_activity = _delta(c) or _now()

        chat = Chat(
            id=c["id"],
            owner_user_id=owner_id,
            jid=c.get("jid"),
            type=c["type"],
            title=c.get("title"),
            description=c.get("description"),
            profile_picture_url=c.get("profile_picture_url"),
            contact_id=contact_id,
            last_activity_at=last_activity,
            unread_count=int(c.get("unread_count", 0)),
            unread_mention_count=int(c.get("unread_mention_count", 0)),
            marked_unread=bool(c.get("marked_unread", False)),
            is_favorite=bool(c.get("is_favorite", False)),
            is_pinned=bool(c.get("is_pinned", False)),
            pin_order=c.get("pin_order"),
            is_archived=bool(c.get("is_archived", False)),
            muted_until=_muted_until(c.get("muted_until_days")),
            draft_text=c.get("draft_text"),
            draft_updated_at=_delta({"minutes_ago": c["draft_updated_minutes_ago"]})
            if "draft_updated_minutes_ago" in c
            else None,
            ephemeral_duration=int(c.get("ephemeral_duration", 0)),
        )
        db.add(chat)
        db.flush()
        result[c["id"]] = c["id"]

        if c["type"] == "group" and c.get("group"):
            _seed_group_info(db, chat.id, c["group"])
        elif c["type"] == "channel" and c.get("channel"):
            _seed_channel_info(db, chat.id, c["channel"])

        for label_id in c.get("labels", []):
            db.add(ChatLabel(chat_id=chat.id, label_id=label_id))

        last_msg_id, preview = _seed_messages(
            db, chat.id, owner_id, c.get("messages", []), contact_ids, chat_type=c["type"]
        )
        if last_msg_id is not None:
            chat.last_message_id = last_msg_id
            chat.last_message_preview = preview

    db.flush()
    return result


def _seed_group_info(db, chat_id: str, g: dict[str, Any]) -> None:
    db.add(
        GroupInfo(
            chat_id=chat_id,
            subject=g["subject"],
            description=g.get("description"),
            is_announcement=bool(g.get("is_announcement", False)),
            who_can_send_messages=g.get("who_can_send_messages", "all"),
            who_can_edit_info=g.get("who_can_edit_info", "all"),
            who_can_add_members=g.get("who_can_add_members", "all"),
            approve_new_members=bool(g.get("approve_new_members", False)),
            invite_via_link_enabled=bool(g.get("invite_via_link_enabled", False)),
            ephemeral_duration=int(g.get("ephemeral_duration", 0)),
            member_count=int(g.get("member_count", 0)),
        )
    )
    db.flush()
    for idx, m in enumerate(g.get("members", [])):
        db.add(
            GroupMember(
                id=f"gm_{chat_id}_{idx}",
                chat_id=chat_id,
                user_jid=m["user_jid"],
                role=m.get("role", "member"),
            )
        )


def _seed_channel_info(db, chat_id: str, ch: dict[str, Any]) -> None:
    db.add(
        ChannelInfo(
            chat_id=chat_id,
            name=ch["name"],
            description=ch.get("description"),
            is_verified=bool(ch.get("is_verified", False)),
            state=ch.get("state", "active"),
            visibility=ch.get("visibility", "public"),
            reactions_mode=ch.get("reactions_mode", "all"),
            follower_count=int(ch.get("follower_count", 0)),
            net_follows_30d=int(ch.get("net_follows_30d", 0)),
            is_owner=bool(ch.get("is_owner", False)),
            is_following=bool(ch.get("is_following", True)),
            category=ch.get("category"),
            activity_score=int(ch.get("activity_score", 0)),
            is_featured=bool(ch.get("is_featured", False)),
        )
    )


# Directory channels default to the "India" region; these well-known global
# channels get their home region so the directory's Region filter is meaningful.
_CHANNEL_REGION_OVERRIDES: dict[str, str] = {
    "dir_netflix": "United States",
    "dir_spotify": "Sweden",
    "dir_duolingo": "United States",
    "dir_marca": "Spain",
    "dir_real_madrid": "Spain",
    "dir_geglobo": "Brazil",
    "dir_bein_sports": "Qatar",
    "dir_tsn": "Canada",
    "dir_bbc_news": "United Kingdom",
    "ent_001": "United States",  # Marvel Cinematic Universe
    "ent_007": "United States",  # Hollywood Buzz
    "ent_010": "South Korea",  # K-Pop Hub
    "ent_003": "Japan",  # Anime World
    "spo_001": "United Kingdom",  # Premier League Daily
    "spo_002": "Spain",  # FC Barcelona
    "spo_003": "United Kingdom",  # Manchester United
    "spo_006": "United States",  # NBA Courtside
    "spo_008": "United Kingdom",  # Liverpool FC
    "spo_009": "United Kingdom",  # F1 Pit Wall
    "spo_012": "Germany",  # Bayern München
    "spo_016": "Spain",  # La Liga Center
    "spo_019": "Italy",  # Juventus FC
    "spo_023": "France",  # Paris Saint-Germain
    "spo_026": "United Kingdom",  # Chelsea FC
    "spo_033": "United States",  # Inter Miami CF
    "org_027": "United States",  # MIT Open Learning
    "org_029": "United States",  # Wikimedia Foundation
}


def _region_for(ch: dict) -> str:
    """Region for a directory channel — explicit JSON `region`, else a global
    override by id, else the default "India"."""
    return ch.get("region") or _CHANNEL_REGION_OVERRIDES.get(ch["id"], "India")


def _seed_channel_directory(db, owner_id: str) -> None:
    """Seed the discoverable channels behind the "Find channels" directory.

    Each entry becomes a Chat(type=channel) + ChannelInfo(is_following=False,
    is_owner=False) owned by the seed user — so it shows up in the directory and
    can be followed via the existing POST /chats/{id}/follow. ``created_days_ago``
    staggers Chat.created_at so the "New" filter has a meaningful order.
    """
    if not CHANNEL_DIRECTORY_FILE.exists():
        return
    payload = json.loads(CHANNEL_DIRECTORY_FILE.read_text(encoding="utf-8"))
    now = _now()
    for ch in payload.get("channels", []):
        created_at = now - timedelta(days=int(ch.get("created_days_ago", 0)))
        chat = Chat(
            id=ch["id"],
            owner_user_id=owner_id,
            jid=f"{ch['id']}@newsletter",
            type="channel",
            profile_picture_url=ch.get("profile_picture_url"),
            last_activity_at=created_at,
            created_at=created_at,
        )
        db.add(chat)
        db.flush()
        db.add(
            ChannelInfo(
                chat_id=chat.id,
                name=ch["name"],
                description=ch.get("description"),
                is_verified=bool(ch.get("is_verified", False)),
                follower_count=int(ch.get("follower_count", 0)),
                net_follows_30d=int(ch.get("net_follows_30d", 0)),
                is_owner=False,
                is_following=False,
                category=ch.get("category"),
                activity_score=int(ch.get("activity_score", 0)),
                is_featured=bool(ch.get("is_featured", False)),
                region=_region_for(ch),
            )
        )

        # Seed each channel's posts so opening it shows content (not empty).
        msgs = _channel_post_messages(ch)
        last_id, preview = _seed_messages(
            db, chat.id, owner_id, msgs, {}, chat_type="channel"
        )
        if last_id is not None:
            chat.last_message_id = last_id
            chat.last_message_preview = preview
            # Newest post is ~3h ago (see _channel_post_messages).
            chat.last_activity_at = now - timedelta(hours=3)
    db.flush()


# Rotating reaction emojis for generated channel posts.
_POST_EMOJIS = ["👍", "❤️", "🔥", "🎉", "😂", "👏", "🙌", "💯"]


def _default_posts(name: str) -> list[str]:
    """Fallback posts for directory channels that ship without authored text."""
    return [
        f"Welcome to {name}! 🎉 Follow for the latest updates.",
        f"Thanks for being here — lots more from {name} coming soon. 🙌",
    ]


def _channel_post_messages(ch: dict[str, Any]) -> list[dict[str, Any]]:
    """Build channel-post message dicts (text + view/reaction stats) for a
    directory channel. Newest last; view counts scale with follower_count so
    bigger channels show bigger numbers. Deterministic (no randomness)."""
    posts = ch.get("posts") or _default_posts(ch["name"])
    followers = int(ch.get("follower_count", 0))
    base_views = max(60, int(followers * 0.06))
    out: list[dict[str, Any]] = []
    n = len(posts)
    for i, text in enumerate(posts):
        # i=0 is oldest; newest (i=n-1) lands ~3h ago, each older one +8h.
        hours = 3 + (n - 1 - i) * 8
        views = max(20, base_views // (i + 1))
        e1 = _POST_EMOJIS[i % len(_POST_EMOJIS)]
        e2 = _POST_EMOJIS[(i + 3) % len(_POST_EMOJIS)]
        out.append(
            {
                "id": f"{ch['id']}_p{i}",
                "from_me": False,
                "type": "text",
                "body": str(text),
                "hours_ago": hours,
                "status": "READ",
                "channel_post": {
                    "view_count": views,
                    "reaction_counts": {
                        e1: max(1, views // 12),
                        e2: max(1, views // 35),
                    },
                    "forward_count": max(1, views // 50),
                },
            }
        )
    return out


def _seed_messages(
    db,
    chat_id: str,
    owner_id: str,
    items: list[dict[str, Any]],
    contact_ids: dict[str, str],
    *,
    chat_type: str,
) -> tuple[Optional[str], Optional[str]]:
    """Return (last_message_id, last_message_preview)."""
    last_id: Optional[str] = None
    last_preview: Optional[str] = None

    # Sort by relative-time so the "last" message is the most recent
    sorted_items = sorted(items, key=lambda m: -_offset_secs(m))

    for m in items:
        ts = _delta(m) or _now()
        msg_id = m["id"]
        status = _STATUS.get(m.get("status", "PENDING"), 1)
        msg = Message(
            id=msg_id,
            stanza_id=m.get("stanza_id"),
            chat_id=chat_id,
            sender_jid=m.get("sender_jid"),
            from_me=bool(m.get("from_me", False)),
            timestamp=ts,
            type=m["type"],
            status=status,
            mentions=m.get("mentions"),
        )
        db.add(msg)
        db.flush()

        _apply_pin(msg, ts, m.get("pinned"))

        mtype = m["type"]
        if mtype in ("text", "system"):
            db.add(MessageText(message_id=msg_id, body=m["body"]))
        elif mtype in {"image", "video", "audio", "document", "sticker"}:
            media = m.get("media") or {}
            db.add(
                MessageMedia(
                    message_id=msg_id,
                    media_type=mtype,
                    url=media.get("url", ""),
                    mimetype=media.get("mimetype"),
                    file_length=media.get("file_length"),
                    file_name=media.get("file_name"),
                    page_count=media.get("page_count"),
                    caption=m.get("caption") or media.get("caption"),
                    width=media.get("width"),
                    height=media.get("height"),
                    seconds=media.get("seconds"),
                    ptt=bool(media.get("ptt", False)),
                    is_animated=bool(media.get("is_animated", False)),
                    gif_playback=bool(media.get("gif_playback", False)),
                )
            )
        elif mtype == "interactive":
            iv = m.get("interactive") or {}
            db.add(
                InteractiveMessage(
                    message_id=msg_id,
                    kind=iv.get("kind", "buttons"),
                    header_text=iv.get("header_text"),
                    body_text=iv.get("body_text", ""),
                    footer_text=iv.get("footer_text"),
                    list_button_text=iv.get("list_button_text"),
                    sections=iv.get("sections"),
                    buttons=iv.get("buttons"),
                )
            )
        elif mtype == "poll":
            poll_spec = m.get("poll") or {}
            db.add(
                MessagePoll(
                    message_id=msg_id,
                    question=poll_spec.get("question", ""),
                    allow_multiple=bool(poll_spec.get("allow_multiple", False)),
                )
            )
            db.flush()
            for opt_idx, opt in enumerate(poll_spec.get("options", [])):
                opt_id = f"{msg_id}_opt{opt_idx}"
                db.add(
                    PollOption(
                        id=opt_id,
                        message_id=msg_id,
                        idx=opt_idx,
                        text=opt.get("text", ""),
                    )
                )
                for voter_jid in opt.get("votes", []):
                    db.add(
                        PollVote(
                            option_id=opt_id,
                            voter_jid=voter_jid,
                            created_at=ts,
                        )
                    )
        elif mtype == "event":
            ev = m.get("event") or {}
            starts_at = _delta(ev) or ts
            duration_minutes = ev.get("duration_minutes")
            ends_at = (
                starts_at + timedelta(minutes=float(duration_minutes))
                if duration_minutes is not None
                else None
            )
            db.add(
                MessageEvent(
                    message_id=msg_id,
                    name=ev.get("name", ""),
                    description=ev.get("description"),
                    starts_at=starts_at,
                    ends_at=ends_at,
                    location=ev.get("location"),
                    call_link=bool(ev.get("call_link", False)),
                    call_type=ev.get("call_type"),
                    require_approval=bool(ev.get("require_approval", False)),
                    is_cancelled=bool(ev.get("is_cancelled", False)),
                )
            )

        for r in m.get("reactions", []):
            db.add(
                MessageReaction(
                    message_id=msg_id,
                    reactor_jid=r["reactor_jid"],
                    emoji=r["emoji"],
                    sender_timestamp_ms=r.get("sender_timestamp_ms"),
                )
            )

        cp = m.get("channel_post")
        if cp:
            db.add(
                ChannelPost(
                    message_id=msg_id,
                    view_count=int(cp.get("view_count", 0)),
                    reaction_counts=cp.get("reaction_counts", {}),
                    forward_count=int(cp.get("forward_count", 0)),
                )
            )

        # Track latest by timestamp
        if last_id is None or ts > _msg_ts(db, last_id):
            last_id = msg_id
            last_preview = _preview_for_message(m, chat_type)

    return last_id, last_preview


def _offset_secs(m: dict[str, Any]) -> float:
    if "minutes_ago" in m:
        return float(m["minutes_ago"]) * 60
    if "hours_ago" in m:
        return float(m["hours_ago"]) * 3600
    if "days_ago" in m:
        return float(m["days_ago"]) * 86400
    return 0.0


def _msg_ts(db, msg_id: str) -> datetime:
    msg = db.query(Message).filter(Message.id == msg_id).first()
    return msg.timestamp if msg else datetime.min


def _preview_for_message(m: dict[str, Any], chat_type: str) -> str:
    mtype = m["type"]
    if mtype in ("text", "system"):
        return _truncate_preview(m.get("body", ""))
    if mtype == "image":
        cap = m.get("caption") or (m.get("media") or {}).get("caption") or "Photo"
        return f"📷 {_truncate_preview(cap)}"
    if mtype == "video":
        return "🎥 Video"
    if mtype == "audio":
        return "🎙 Voice message"
    if mtype == "document":
        media = m.get("media") or {}
        return f"📄 {media.get('file_name','Document')}"
    if mtype == "sticker":
        return "Sticker"
    if mtype == "interactive":
        iv = m.get("interactive") or {}
        return _truncate_preview(iv.get("body_text", "Interactive message"))
    if mtype == "poll":
        q = (m.get("poll") or {}).get("question", "Poll")
        return f"📊 {_truncate_preview(q)}"
    if mtype == "event":
        name = (m.get("event") or {}).get("name", "Event")
        return f"📅 {_truncate_preview(name)}"
    return mtype.capitalize()


# ─────────────────────────────────────────────────────────────────────────────
# Statuses + broadcast lists
# ─────────────────────────────────────────────────────────────────────────────


def _seed_statuses(
    db, owner_id: str, items: list[dict[str, Any]], contact_ids: dict[str, str]
) -> None:
    db.query(Status).filter(Status.sender_user_id == owner_id).delete()
    for s in items:
        created = _delta(s) or _now()
        expires_hours = float(s.get("expires_in_hours", 24))
        st = Status(
            id=s["id"],
            sender_user_id=owner_id,
            type=s["type"],
            text_content=s.get("text_content"),
            media_url=s.get("media_url"),
            background_color=s.get("background_color"),
            font=s.get("font"),
            caption=s.get("caption"),
            created_at=created,
            expires_at=created + timedelta(hours=expires_hours),
            audience=s.get("audience", "my_contacts"),
        )
        db.add(st)
        db.flush()
        for viewer in s.get("viewers", []):
            viewer_id = contact_ids.get(viewer, viewer)
            db.add(StatusView(status_id=st.id, viewer_user_id=viewer_id))


def _seed_broadcast_lists(
    db,
    owner_id: str,
    items: list[dict[str, Any]],
    chat_ids: dict[str, str],
) -> None:
    db.query(BroadcastList).filter(BroadcastList.owner_user_id == owner_id).delete()
    for b in items:
        db.add(BroadcastList(id=b["id"], owner_user_id=owner_id, name=b["name"]))
        db.flush()
        for cid in b.get("recipient_chat_ids", []):
            if cid in chat_ids:
                db.add(BroadcastListMember(broadcast_list_id=b["id"], chat_id=cid))


# ─────────────────────────────────────────────────────────────────────────────
# Communities
# ─────────────────────────────────────────────────────────────────────────────


def _seed_communities(
    db,
    owner_id: str,
    items: list[dict[str, Any]],
    chat_ids: dict[str, str],
) -> None:
    db.query(Community).filter(Community.owner_user_id == owner_id).delete()
    for ci, c in enumerate(items):
        db.add(
            Community(
                id=c["id"],
                owner_user_id=owner_id,
                name=c["name"],
                description=c.get("description"),
                profile_picture_url=c.get("profile_picture_url"),
                created_by_name=c.get("created_by_name"),
                sort_order=int(c.get("sort_order", ci)),
            )
        )
        db.flush()
        for gi, g in enumerate(c.get("groups", [])):
            la = g.get("last_activity")
            last_activity = _delta(la) if la else None
            chat_id = g.get("chat_id")
            db.add(
                CommunityGroup(
                    id=g["id"],
                    community_id=c["id"],
                    chat_id=chat_id if chat_id in chat_ids else None,
                    name=g["name"],
                    profile_picture_url=g.get("profile_picture_url"),
                    is_announcement=bool(g.get("is_announcement", False)),
                    is_member=bool(g.get("is_member", True)),
                    member_count=int(g.get("member_count", 0)),
                    last_message_preview=g.get("last_message_preview"),
                    last_message_sender_prefix=g.get("last_message_sender_prefix"),
                    last_activity_at=last_activity,
                    unread_count=int(g.get("unread_count", 0)),
                    sort_order=int(g.get("sort_order", gi)),
                )
            )
        for ai, a in enumerate(c.get("admins", [])):
            db.add(
                CommunityAdmin(
                    id=a["id"],
                    community_id=c["id"],
                    name=a.get("name"),
                    phone_e164=a.get("phone_e164"),
                    about=a.get("about"),
                    profile_picture_url=a.get("profile_picture_url"),
                    sort_order=int(a.get("sort_order", ai)),
                )
            )
        for mi, m in enumerate(c.get("members", [])):
            db.add(
                CommunityMember(
                    id=m["id"],
                    community_id=c["id"],
                    name=m.get("name"),
                    about=m.get("about"),
                    profile_picture_url=m.get("profile_picture_url"),
                    role=m.get("role", "member"),
                    is_self=bool(m.get("is_self", False)),
                    sort_order=int(m.get("sort_order", mi)),
                )
            )
