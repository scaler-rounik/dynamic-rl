"""Inbox rule tools (Settings > Mail > Rules): list, create, edit, turn on / off, delete.

The rule editor stores what its pickers show: each condition is ``{id, value (the option's
label), input (the typed text), flagValue (the Flag / Importance choice)}`` and each action
``{id, value, folder (the folder picker's label), route (the typed address)}``. The tools build
exactly that and refuse what the editor cannot produce (a greyed-out condition, a non-address in
a People condition, more than 300 characters of typed text).
"""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from pydantic import BaseModel, Field

from outlook_mcp import client, constants, mailbox
from outlook_mcp.mailbox import Folders
from outlook_mcp.tools._common import additive, mutating, read_only

_CONDITION_GROUP = {opt: group for group, opts in constants.RULE_CONDITION_GROUPS for opt in opts}
_ACTIONS = [opt for _, opts in constants.RULE_ACTION_GROUPS for opt in opts]


class RuleCondition(BaseModel):
    """One condition (or exception) of a rule."""

    condition: str = Field(description="The option as the editor lists it, e.g. 'From', 'Subject includes', "
                                       "'Has attachment', 'Importance', 'Flag', \"I'm on the To line\".")
    value: str | None = Field(default=None, description="From / To / Emails received for others: an email address; "
                              "Subject includes / Subject or body includes: the words; Importance: High, Normal or "
                              "Low; Flag: Any, Call, Follow up, ... ; nothing for the other options.")


class RuleAction(BaseModel):
    """One action of a rule."""

    action: str = Field(description="'Move to', 'Copy to', 'Delete', 'Pin to top', 'Mark as read', 'Mark as Junk', "
                                    "'Mark with importance', 'Categorize', 'Forward to', 'Forward as attachment', "
                                    "'Redirect to'.")
    folder: str | None = Field(default=None, description="Move to / Copy to: the folder - Inbox, Archive, Deleted Items, "
                               "Drafts, Sent Items, Junk Email or one of your folders.")
    address: str | None = Field(default=None, description="Forward to / Forward as attachment / Redirect to: the address.")


def _match(text: str, options: list[str], what: str) -> str:
    for option in options:
        if text.strip().lower() == option.lower():
            return option
    raise ToolError(f"Unknown {what} '{text}'. Choose one of: {', '.join(options)}.")


def build_conditions(items: list[RuleCondition] | None, prefix: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    taken: set[str] = set()
    for index, item in enumerate(items or [], start=1):
        option = _match(item.condition, list(_CONDITION_GROUP), f"{prefix} option")
        group = _CONDITION_GROUP[option]
        if group in constants.RULE_DISABLED_GROUPS or option in constants.RULE_DISABLED_OPTIONS:
            raise ToolError(f"The {prefix} '{option}' is greyed out in the app's rule editor and cannot be chosen.")
        if option in taken:
            raise ToolError(f"The {prefix} '{option}' is used twice; the editor offers each option once per rule.")
        taken.add(option)
        entry = {"id": f"{prefix}-{index}", "value": option, "input": "", "flagValue": ""}
        value = (item.value or "").strip()
        if group in constants.RULE_TEXT_GROUPS:
            if not value:
                raise ToolError(f"The {prefix} '{option}' needs a value ({'an email address' if group == 'People' else 'words to look for'}).")
            if group == "People" and not constants.RULE_RECIPIENT_RE.match(value):
                raise ToolError(f"'{value}' is not an email address: Please add a recipient (the '{option}' {prefix} needs one).")
            entry["input"] = value
        elif option == "Importance":
            entry["flagValue"] = _match(value or "", constants.RULE_IMPORTANCE_VALUES, "importance")
        elif option == "Flag":
            entry["flagValue"] = _match(value or "", constants.RULE_FLAG_VALUES, "flag")
        elif value:
            raise ToolError(f"The {prefix} '{option}' takes no value.")
        out.append(entry)
    return out


def build_actions(items: list[RuleAction], folders: Folders) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    picker = list(constants.RULE_SYSTEM_FOLDERS) + [f["name"] for f in folders.rows if f.get("folder_type") == "user"]
    for index, item in enumerate(items, start=1):
        action = _match(item.action, _ACTIONS, "action")
        entry = {"id": f"action-{index}", "value": action, "folder": "", "route": ""}
        if action in constants.RULE_FOLDER_ACTIONS and action != "Delete":
            if not (item.folder or "").strip():
                raise ToolError(f"The action '{action}' needs a folder: {', '.join(picker)}.")
            entry["folder"] = _match(item.folder or "", picker, "folder")
        elif item.folder:
            if action != "Delete":
                raise ToolError(f"The action '{action}' takes no folder.")
            entry["folder"] = _match(item.folder, picker, "folder")
        if action in constants.RULE_ROUTE_ACTIONS:
            if not (item.address or "").strip():
                raise ToolError(f"The action '{action}' needs an address.")
            entry["route"] = (item.address or "").strip()
        elif item.address:
            raise ToolError(f"The action '{action}' takes no address.")
        out.append(entry)
    return out


def _check_length(name: str, conditions: list[dict[str, Any]], actions: list[dict[str, Any]],
                  exceptions: list[dict[str, Any]] | None) -> None:
    total = name + "".join(c["input"] + c["flagValue"] for c in conditions) \
        + "".join(a["folder"] + a["route"] for a in actions) \
        + "".join(e["input"] + e["flagValue"] for e in exceptions or [])
    if len(total) > constants.RULE_TEXT_LIMIT:
        raise ToolError(
            f"The rule is too long: its name and typed values come to {len(total)} characters and the app allows "
            f"{constants.RULE_TEXT_LIMIT}."
        )


def _describe(rule: dict[str, Any]) -> str:
    """The sentence the rules list shows under a rule (``describeRule``)."""
    def cond(c: dict[str, Any]) -> str:
        if not c.get("value"):
            return ""
        if c.get("input"):
            return f"{c['value']} {c['input']}"
        if c.get("flagValue"):
            return f"{c['value']} {c['flagValue']}"
        return str(c["value"])

    def act(a: dict[str, Any]) -> str:
        if not a.get("value"):
            return ""
        if a.get("folder"):
            return f"{a['value']} '{a['folder']}'"
        if a.get("route"):
            return f"{a['value']} {a['route']}"
        return str(a["value"])

    conditions = " and ".join(x for x in map(cond, rule.get("conditions") or []) if x)
    actions = ", ".join(x for x in map(act, rule.get("actions") or []) if x)
    exceptions = " and ".join(x for x in map(cond, rule.get("exceptions") or []) if x)
    base = f"If {conditions}, then {actions}" if conditions else actions
    if exceptions:
        base = f"{base}, except when {exceptions}"
    return f"{base} and stop processing more rules." if rule.get("stop_processing") else f"{base}."


def _view(rule: dict[str, Any]) -> dict[str, Any]:
    return {
        "rule_id": rule["id"], "name": rule["name"], "enabled": rule.get("enabled"), "order": rule.get("order"),
        "description": _describe(rule),
        "conditions": rule.get("conditions") or [], "actions": rule.get("actions") or [],
        "exceptions": rule.get("exceptions"), "stop_processing": rule.get("stop_processing"),
    }


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("List Mail Rules"))
    def list_mail_rules() -> dict[str, Any]:
        """The inbox rules of Settings > Mail > Rules, in their order: name, on/off, the sentence
        describing them, and their conditions, actions and exceptions."""
        all_rules = mailbox.rules()
        return {"rules": [_view(r) for r in all_rules], "count": len(all_rules)}

    @mcp.tool(annotations=additive("Create Mail Rule"))
    def create_mail_rule(
        name: str,
        conditions: list[RuleCondition],
        actions: list[RuleAction],
        exceptions: list[RuleCondition] | None = None,
        stop_processing: bool = True,
    ) -> dict[str, Any]:
        """Create an inbox rule (+ Add new rule: name, conditions, actions, optional exceptions,
        'Stop processing more rules', Save). The new rule is on and goes last.

        Conditions the editor offers: From, To, Emails received for others (each with an email
        address); I'm on the To line, I'm on the Cc line, I'm on the To or Cc line, I'm not on the
        To line, I'm the only recipient; Subject includes, Subject or body includes (with words);
        Importance (High / Normal / Low); Flag (Any, Call, Do not forward, Follow up, Forward, For
        your information, No response necessary, Mark as read, Reply, Reply to all, Review); Has
        attachment. (Keywords, Message size, Received, Apply to all messages, Type and Sensitivity
        are greyed out in the editor.) Each option once per rule.

        Actions: Move to / Copy to (with a folder), Delete, Pin to top, Mark as read, Mark as Junk,
        Mark with importance, Categorize, Forward to / Forward as attachment / Redirect to (with an
        address). At least one condition and one action; the name and typed values together at
        most 300 characters.
        """
        trimmed = (name or "").strip()
        if not trimmed:
            raise ToolError("The rule needs a name.")
        built_conditions = build_conditions(conditions, "condition")
        if not built_conditions:
            raise ToolError("Add at least one condition.")
        if not actions:
            raise ToolError("Add at least one action.")
        built_actions = build_actions(actions, Folders())
        built_exceptions = build_conditions(exceptions, "exception") if exceptions else None
        _check_length(trimmed, built_conditions, built_actions, built_exceptions)
        created = client.post("/api/mail-rules", {
            "name": trimmed, "conditions": built_conditions, "actions": built_actions,
            "exceptions": built_exceptions or None, "stop_processing": stop_processing,
        })
        return {"created": True, **_view(created)}

    @mcp.tool(annotations=mutating("Update Mail Rule"))
    def update_mail_rule(
        rule: str,
        new_name: str | None = None,
        conditions: list[RuleCondition] | None = None,
        actions: list[RuleAction] | None = None,
        exceptions: list[RuleCondition] | None = None,
        remove_exceptions: bool = False,
        stop_processing: bool | None = None,
    ) -> dict[str, Any]:
        """Edit a rule (its pencil: change name, conditions, actions, exceptions, Save).

        rule: id or name. conditions / actions / exceptions replace the rule's whole list when
        given (same choices as create_mail_rule); remove_exceptions=true drops the exceptions.
        """
        current = mailbox.resolve_rule(rule)
        trimmed = (new_name if new_name is not None else current["name"]).strip()
        if not trimmed:
            raise ToolError("The rule needs a name.")
        built_conditions = build_conditions(conditions, "condition") if conditions is not None else current.get("conditions") or []
        if not built_conditions:
            raise ToolError("A rule needs at least one condition.")
        built_actions = build_actions(actions, Folders()) if actions is not None else current.get("actions") or []
        if not built_actions:
            raise ToolError("A rule needs at least one action.")
        if remove_exceptions and exceptions:
            raise ToolError("Give exceptions or remove_exceptions=true, not both.")
        built_exceptions = None if remove_exceptions else (
            build_conditions(exceptions, "exception") if exceptions is not None else current.get("exceptions"))
        _check_length(trimmed, built_conditions, built_actions, built_exceptions)
        updated = client.put(f"/api/mail-rules/{current['id']}", {
            "name": trimmed, "conditions": built_conditions, "actions": built_actions,
            "exceptions": built_exceptions,
            "stop_processing": current.get("stop_processing") if stop_processing is None else stop_processing,
        })
        return {"updated": True, **_view(updated)}

    @mcp.tool(annotations=mutating("Set Mail Rule Enabled"))
    def set_mail_rule_enabled(rule: str, enabled: bool) -> dict[str, Any]:
        """Turn an inbox rule on or off (its toggle in Settings > Mail > Rules). rule: id or name."""
        current = mailbox.resolve_rule(rule)
        if bool(current.get("enabled")) == enabled:
            return {"changed": False, "note": f"The rule is already {'on' if enabled else 'off'}.", **_view(current)}
        updated = client.patch(f"/api/mail-rules/{current['id']}/toggle", {"enabled": enabled})
        return {"changed": True, **_view(updated)}

    @mcp.tool(annotations=mutating("Delete Mail Rule"))
    def delete_mail_rule(rule: str) -> dict[str, Any]:
        """Delete an inbox rule (its bin icon in Settings > Mail > Rules, confirmed). rule: id or name."""
        current = mailbox.resolve_rule(rule)
        client.delete(f"/api/mail-rules/{current['id']}")
        return {"deleted": True, "rule_id": current["id"], "name": current["name"]}
