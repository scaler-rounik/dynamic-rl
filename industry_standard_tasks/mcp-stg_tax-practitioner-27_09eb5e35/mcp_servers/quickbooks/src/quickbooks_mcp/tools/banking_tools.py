"""Banking: the bank feed (connected accounts and their downloaded transactions: categorize, payee, post, exclude,
split) and bank rules."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from pydantic import BaseModel, Field

from quickbooks_mcp import client, store
from quickbooks_mcp.tools import _sales
from quickbooks_mcp.tools._common import additive, compact, destructive, nothing_to_change, one_of, read_only, require_found, result
from quickbooks_mcp.tools.customer_tools import customer_or_error
from quickbooks_mcp.tools.vendor_tools import vendor_or_error

FEED_FILTERS = ("money_in", "money_out", "ready_to_post", "suggested_matches", "transfers", "rules", "missing_from_to",
                "uncategorized")
TEXT_OPERATORS = ("Contains", "Is exactly", "Doesn't contain")
AMOUNT_OPERATORS = ("Is exactly", "Is less than", "Is greater than")
MONEY_OUT_TYPES = ("Expense", "Transfer", "Check", "Credit card payment")
MONEY_IN_TYPES = ("Deposit", "Sales Receipt", "Transfer")


class SplitLine(BaseModel):
    """One line of a split bank transaction: a category line, or a product / service line."""

    amount: Annotated[float, Field(description="Line amount (the lines must add up to the transaction amount).")]
    category_account_id: Annotated[int | None, Field(description="Category account (list_accounts) for a category line.")] = None
    item_id: Annotated[int | None, Field(description="Product / service (list_items) for a product line.")] = None
    quantity: float | None = None
    rate: float | None = None
    description: str | None = None


class RuleCondition(BaseModel):
    """One 'if' condition of a bank rule."""

    field: Annotated[Literal["description", "bank_text", "amount"], Field(description="description, bank_text or amount.")]
    operator: Annotated[str, Field(description="Text: Contains, Is exactly, Doesn't contain. Amount: Is exactly, Is less than, Is greater than.")]
    value: Annotated[str, Field(description="The text or amount to compare with.")]


class RuleSplitLine(BaseModel):
    """One split line of a bank rule's action."""

    value: Annotated[float, Field(description="Percentage (split_by percentage; lines add up to 100) or amount.")]
    category_account_id: Annotated[int, Field(description="Category account (list_accounts).")]


async def bank_txn(txn_id: int, arg: str = "transaction_id") -> dict[str, Any]:
    return await require_found(f"/bank-transactions/{txn_id}", "Bank transaction", arg, txn_id)


def _conditions(conditions: list[RuleCondition]) -> list[dict[str, Any]]:
    out = []
    for index, cond in enumerate(conditions):
        allowed = AMOUNT_OPERATORS if cond.field == "amount" else TEXT_OPERATORS
        operator = one_of(cond.operator, allowed, f"conditions[{index}].operator")
        if not str(cond.value).strip():
            continue
        out.append({"field": cond.field, "operator": operator, "value": str(cond.value).strip()})
    if not out:
        raise ToolError("You need to set at least one condition (with a value) to save the rule.")
    return out


def register(mcp: FastMCP) -> None:
    # ── bank feed ────────────────────────────────────────────────────────
    @mcp.tool(annotations=read_only("Bank feed accounts"))
    async def list_bank_accounts() -> dict[str, Any]:
        """The account tiles of the Banking page: each connected bank / card account with its bank balance, its balance
        in QuickBooks and how many downloaded transactions wait for review."""
        rows = await store.fetch("/bank-transactions/accounts") or []
        return {"total": len(rows), "items": rows}

    @mcp.tool(annotations=read_only("List bank transactions"))
    async def list_bank_transactions(
        account_id: Annotated[int | None, Field(description="Bank account (list_bank_accounts); default every account.")] = None,
        status: Annotated[Literal["pending", "posted", "excluded"], Field(description="The page's tabs: pending (For review), "
                                                                                     "posted (Categorized / Posted), excluded.")] = "pending",
        date_from: Annotated[str | None, Field(description="YYYY-MM-DD.")] = None,
        date_to: Annotated[str | None, Field(description="YYYY-MM-DD.")] = None,
        filter: Annotated[str | None, Field(description="money_in, money_out, ready_to_post, suggested_matches, transfers, rules, "
                                                        "missing_from_to, uncategorized.")] = None,
        search: Annotated[str | None, Field(description="Part of the bank description or payee.")] = None,
        limit: Annotated[int, Field(description="Rows per page (1-200).")] = 50,
        offset: Annotated[int, Field(description="Rows to skip.")] = 0,
    ) -> dict[str, Any]:
        """Downloaded bank transactions of the Banking page: date, bank description, spent / received, payee, category,
        match and rule status, newest first."""
        store.check_page(limit, offset)
        params = {"account_id": account_id, "status": status, "from_date": store.iso_date(date_from, "date_from"),
                  "to_date": store.iso_date(date_to, "date_to"), "filter": one_of(filter, FEED_FILTERS, "filter"),
                  "search": search, "sort_by": "txn_date", "sort_dir": "desc", "page": 1, "page_size": min(offset + limit, 300)}
        data = await store.fetch("/bank-transactions", **params) or {}
        rows = list(data.get("transactions") or [])[offset:offset + limit]
        total = int(data.get("total") or 0)
        return {"total": total, "count": len(rows), "offset": offset, "limit": limit,
                "has_more": offset + len(rows) < total, "items": rows}

    @mcp.tool(annotations=read_only("Get bank transaction"))
    async def get_bank_transaction(transaction_id: Annotated[int, Field(description="Bank transaction id.")]) -> dict[str, Any]:
        """One downloaded bank transaction with its split lines (when it was split) and the rule applied to it."""
        txn = await bank_txn(transaction_id)
        splits = await store.fetch(f"/bank-transactions/{transaction_id}/split") or []
        return {**txn, "split_lines": splits}

    async def patch_txn(txn_id: int, body: dict[str, Any], label: str) -> dict[str, Any]:
        await bank_txn(txn_id)
        updated = await client.patch(f"/bank-transactions/{txn_id}", body)
        return result("updated", label, updated, transaction_id=txn_id)

    @mcp.tool(annotations=destructive("Categorize bank transaction"))
    async def categorize_bank_transaction(
        transaction_id: Annotated[int, Field(description="Bank transaction id.")],
        category_account_id: Annotated[int, Field(description="Category account (list_accounts).")],
    ) -> dict[str, Any]:
        """Pick the category of a downloaded transaction (the Category cell): stores the account's name and id."""
        name = await _sales.account_name(category_account_id, "category_account_id")
        return await patch_txn(transaction_id, {"category": name, "category_account_id": category_account_id}, "Bank transaction")

    @mcp.tool(annotations=destructive("Set bank transaction payee"))
    async def set_bank_transaction_payee(
        transaction_id: Annotated[int, Field(description="Bank transaction id.")],
        vendor_id: Annotated[int | None, Field(description="Payee: a vendor.")] = None,
        customer_id: Annotated[int | None, Field(description="Payee: a customer.")] = None,
    ) -> dict[str, Any]:
        """Set the From / To payee of a downloaded transaction to a vendor or a customer (stores the name and the type)."""
        if (vendor_id is None) == (customer_id is None):
            raise ToolError("Give exactly one of 'vendor_id' or 'customer_id'.")
        if vendor_id is not None:
            name, kind = (await vendor_or_error(vendor_id)).get("display_name"), "vendor"
        else:
            name, kind = (await customer_or_error(customer_id)).get("display_name"), "customer"
        return await patch_txn(transaction_id, {"payee_name": name, "payee_type": kind}, "Bank transaction")

    @mcp.tool(annotations=destructive("Post bank transaction"))
    async def post_bank_transaction(
        transaction_id: Annotated[int, Field(description="Bank transaction id (status pending).")],
        match: Annotated[bool, Field(description="false: Post (add it to the books with its category); true: Match (accept "
                                                 "the suggested match).")] = False,
    ) -> dict[str, Any]:
        """Post (add) a reviewed bank transaction to the books (the row's Post / Add button): status 'posted' and a
        register row in the bank account."""
        txn = await bank_txn(transaction_id)
        if txn.get("status") == "posted":
            raise ToolError(f"Bank transaction {transaction_id} is already posted.")
        body = {"status": "posted", "match_status": "matched"} if match else {"status": "posted"}
        updated = await client.patch(f"/bank-transactions/{transaction_id}", body)
        return result("posted", "Bank transaction", updated, transaction_id=transaction_id)

    @mcp.tool(annotations=destructive("Exclude or restore bank transactions"))
    async def set_bank_transactions_status(
        transaction_ids: Annotated[list[int], Field(description="Bank transaction ids (one or several, as the batch action bar).")],
        status: Annotated[Literal["posted", "excluded", "pending"], Field(description="posted (Post / Accept), excluded (Exclude) "
                                                                                     "or pending (Undo / Restore to For review).")],
    ) -> dict[str, Any]:
        """Change the status of downloaded transactions: exclude them from the books, post several at once (batch
        Accept), or undo (back to For review). Posting adds a register row per transaction; undoing a posted one removes
        it."""
        ids = list(dict.fromkeys(transaction_ids))
        if not ids:
            raise ToolError("'transaction_ids' must not be empty.")
        for txn_id in ids:
            await bank_txn(txn_id, "transaction_ids")
        if len(ids) == 1:
            updated = [await client.patch(f"/bank-transactions/{ids[0]}", {"status": status})]
        else:
            updated = await client.patch("/bank-transactions/batch/update", {"ids": ids, "update": {"status": status}})
        return result("updated", "Bank transactions", [{"id": t.get("id"), "status": t.get("status"), "payee_name": t.get("payee_name"),
                                                        "category": t.get("category")} for t in (updated or [])], count=len(ids))

    @mcp.tool(annotations=destructive("Split bank transaction"))
    async def split_bank_transaction(
        transaction_id: Annotated[int, Field(description="Bank transaction id.")],
        lines: Annotated[list[SplitLine], Field(description="Split lines; their amounts must add up to the transaction amount.")],
        payee_name: Annotated[str | None, Field(description="Paid to / received from; default '--Split--'.")] = None,
        memo: str | None = None,
    ) -> dict[str, Any]:
        """Split a downloaded transaction across several categories / products and post it (Split > Split and post):
        the split lines are saved, the transaction's category becomes '--Split--' and it is posted."""
        txn = await bank_txn(transaction_id)
        amount = abs(float(txn.get("spent") or txn.get("received") or 0))
        payload: list[dict[str, Any]] = []
        for index, line in enumerate(lines):
            if line.amount <= 0:
                continue
            if (line.category_account_id is None) == (line.item_id is None):
                raise ToolError(f"lines[{index}]: give exactly one of 'category_account_id' or 'item_id'.")
            if line.category_account_id is not None:
                payload.append({"line_type": "category", "category_account_id": line.category_account_id,
                                "category": await _sales.account_name(line.category_account_id, f"lines[{index}].category_account_id"),
                                "amount": round(line.amount, 2), "description": line.description or None})
            else:
                item = await _sales.item_of(line.item_id, f"lines[{index}].item_id")
                payload.append({"line_type": "product_service", "item_id": line.item_id, "item_name": item.get("name"),
                                "amount": round(line.amount, 2), "description": line.description or None,
                                "qty": line.quantity or None, "rate": line.rate or None})
        if len(payload) < 1:
            raise ToolError("Give at least one split line with a positive amount.")
        if round(sum(p["amount"] for p in payload), 2) != round(amount, 2):
            raise ToolError(f"Split amounts must equal the original transaction amount ({amount:.2f}); they add up to "
                            f"{sum(p['amount'] for p in payload):.2f}.")
        splits = await client.post(f"/bank-transactions/{transaction_id}/split", {"lines": payload})
        posted = await client.patch(f"/bank-transactions/{transaction_id}",
                                    {"status": "posted", "memo": memo or None, "payee_name": payee_name or "--Split--"})
        return result("split and posted", "Bank transaction", posted, transaction_id=transaction_id, split_lines=splits)

    # ── bank rules ───────────────────────────────────────────────────────
    @mcp.tool(annotations=read_only("List bank rules"))
    async def list_bank_rules() -> dict[str, Any]:
        """The Bank rules page: every rule in priority order with its conditions, action (category, payee, type,
        split), whether it auto-adds and whether it is on."""
        rows = await store.fetch_rows("/bank-rules", "rules")
        return {"total": len(rows), "items": store.sort_rows(rows, "priority")}

    @mcp.tool(annotations=read_only("Get bank rule"))
    async def get_bank_rule(rule_id: Annotated[int, Field(description="Bank rule id.")]) -> dict[str, Any]:
        """One bank rule as its edit panel shows it."""
        return await require_found(f"/bank-rules/{rule_id}", "Bank rule", "rule_id", rule_id)

    async def rule_body(v: dict[str, Any]) -> dict[str, Any]:
        """The rule panel's payload, with the values the panel derives (names from ids, nulls for an exclude rule)."""
        exclude = v.get("action_mode") == "exclude"
        direction = v.get("money_direction") or "money_out"
        types = MONEY_IN_TYPES if direction == "money_in" else MONEY_OUT_TYPES
        body: dict[str, Any] = {}
        for key in ("name", "money_direction", "account_id", "match_logic", "action_mode", "auto_add", "is_active"):
            if key in v:
                body[key] = v[key]
        if "conditions" in v:
            body["conditions"] = _conditions(v["conditions"])
        if v.get("account_id"):
            await _sales.account_name(v["account_id"], "account_id")
        if exclude:
            body.update(transaction_type=None, category=None, category_account_id=None, payee_name=None, payee_id=None,
                        product_service=None, customer_id=None, split_by=None, split_lines=None, auto_add=False)
            return body
        if "transaction_type" in v:
            body["transaction_type"] = one_of(v["transaction_type"], types, "transaction_type")
        if "category_account_id" in v:
            cid = v["category_account_id"]
            body["category_account_id"] = cid
            body["category"] = await _sales.account_name(cid, "category_account_id") if cid else None
        if "payee_vendor_id" in v:
            vid = v["payee_vendor_id"]
            body["payee_id"] = vid
            body["payee_name"] = (await vendor_or_error(vid, "payee_vendor_id")).get("display_name") if vid else None
        if "product_item_id" in v:
            iid = v["product_item_id"]
            body["product_service"] = (await _sales.item_of(iid, "product_item_id")).get("name") if iid else None
        if "customer_id" in v:
            if v["customer_id"]:
                await customer_or_error(v["customer_id"])
            body["customer_id"] = v["customer_id"] or None
        if v.get("split_lines"):
            split_by = v.get("split_by") or "percentage"
            lines = []
            for index, line in enumerate(v["split_lines"]):
                lines.append({"value": line.value, "category": await _sales.account_name(line.category_account_id,
                                                                                        f"split_lines[{index}].category_account_id"),
                              "category_account_id": line.category_account_id})
            if split_by == "percentage" and round(sum(l["value"] for l in lines), 2) != 100:
                raise ToolError("Split line percentages must add up exactly to 100%.")
            body.update(split_by=split_by, split_lines=lines, category=None, category_account_id=None, product_service=None)
        return body

    @mcp.tool(annotations=additive("Create bank rule"))
    async def create_bank_rule(
        name: Annotated[str, Field(description="Rule name.")],
        conditions: Annotated[list[RuleCondition], Field(description="The rule's conditions (at least one).")],
        money_direction: Annotated[Literal["money_in", "money_out"], Field(description="Transactions the rule applies to.")] = "money_out",
        account_id: Annotated[int | None, Field(description="Bank account it applies to (list_bank_accounts); default all.")] = None,
        match_logic: Annotated[Literal["all", "any"], Field(description="Match all or any of the conditions.")] = "all",
        action_mode: Annotated[Literal["assign", "exclude"], Field(description="assign (categorize) or exclude matching transactions.")] = "assign",
        transaction_type: Annotated[str | None, Field(description="money_out: Expense (default), Transfer, Check, Credit card payment; "
                                                                  "money_in: Deposit (default), Sales Receipt, Transfer.")] = None,
        category_account_id: Annotated[int | None, Field(description="Category to assign (list_accounts).")] = None,
        payee_vendor_id: Annotated[int | None, Field(description="Payee to assign (a vendor).")] = None,
        product_item_id: Annotated[int | None, Field(description="Product / service to assign (list_items).")] = None,
        customer_id: Annotated[int | None, Field(description="Customer to assign.")] = None,
        split_by: Annotated[Literal["percentage", "amount"] | None, Field(description="Split the category by percentage or amount.")] = None,
        split_lines: Annotated[list[RuleSplitLine] | None, Field(description="Split lines (instead of one category).")] = None,
        auto_add: Annotated[bool, Field(description="Automatically add (post) matching transactions.")] = False,
    ) -> dict[str, Any]:
        """Create a bank rule (Bank rules > New rule > Save). It gets the next priority, and pending downloaded transactions
        are re-checked against the rules."""
        if not name.strip():
            raise ToolError("You need to enter a name for this rule (argument 'name').")
        if action_mode == "assign" and not any([category_account_id, payee_vendor_id, product_item_id, customer_id, split_lines]):
            raise ToolError("You need to set at least one action to save the rule: a category, payee, product or customer.")
        values: dict[str, Any] = {"name": name.strip(), "money_direction": money_direction, "account_id": account_id,
                                  "match_logic": match_logic, "conditions": conditions, "action_mode": action_mode,
                                  "transaction_type": transaction_type or ("Deposit" if money_direction == "money_in" else "Expense"),
                                  "category_account_id": category_account_id, "payee_vendor_id": payee_vendor_id,
                                  "product_item_id": product_item_id, "customer_id": customer_id,
                                  "split_by": split_by, "split_lines": split_lines, "auto_add": auto_add}
        body = await rule_body(values)
        body.setdefault("split_by", None)
        body.setdefault("split_lines", None)
        created = await client.post("/bank-rules", body) or {}
        return result("created", "Bank rule", created, id=created.get("id"))

    @mcp.tool(annotations=destructive("Update bank rule"))
    async def update_bank_rule(
        rule_id: Annotated[int, Field(description="Bank rule id.")],
        name: str | None = None,
        conditions: Annotated[list[RuleCondition] | None, Field(description="New conditions (replace the old ones).")] = None,
        money_direction: Literal["money_in", "money_out"] | None = None,
        account_id: Annotated[int | None, Field(description="Bank account; 0 = all accounts.")] = None,
        match_logic: Literal["all", "any"] | None = None,
        action_mode: Literal["assign", "exclude"] | None = None,
        transaction_type: str | None = None,
        category_account_id: Annotated[int | None, Field(description="Category to assign; 0 clears it.")] = None,
        payee_vendor_id: Annotated[int | None, Field(description="Payee vendor; 0 clears it.")] = None,
        product_item_id: Annotated[int | None, Field(description="Product / service; 0 clears it.")] = None,
        customer_id: Annotated[int | None, Field(description="Customer; 0 clears it.")] = None,
        split_by: Literal["percentage", "amount"] | None = None,
        split_lines: list[RuleSplitLine] | None = None,
        auto_add: bool | None = None,
    ) -> dict[str, Any]:
        """Edit a bank rule from its panel. Only what is passed changes; pending downloaded transactions are re-checked.
        To switch a rule on or off use set_bank_rule_active."""
        current = await get_bank_rule(rule_id)
        given = compact({"name": name, "conditions": conditions, "money_direction": money_direction, "account_id": account_id,
                         "match_logic": match_logic, "action_mode": action_mode, "transaction_type": transaction_type,
                         "category_account_id": category_account_id, "payee_vendor_id": payee_vendor_id,
                         "product_item_id": product_item_id, "customer_id": customer_id, "split_by": split_by,
                         "split_lines": split_lines, "auto_add": auto_add})
        nothing_to_change(given, "update_bank_rule")
        if "account_id" in given and not given["account_id"]:
            given["account_id"] = None
        if "money_direction" in given and "transaction_type" not in given:
            types = MONEY_IN_TYPES if given["money_direction"] == "money_in" else MONEY_OUT_TYPES
            if current.get("transaction_type") not in types:
                given["transaction_type"] = types[0]
        if action_mode is None and current.get("action_mode") == "exclude" and \
                any(key in given for key in ("category_account_id", "payee_vendor_id", "product_item_id", "customer_id", "split_lines")):
            raise ToolError("This rule excludes transactions; pass action_mode='assign' to give it a category, payee or product.")
        body = await rule_body({**given, "money_direction": given.get("money_direction", current.get("money_direction")),
                                "action_mode": given.get("action_mode", current.get("action_mode"))})
        if money_direction is None:
            body.pop("money_direction", None)
        if action_mode is None:
            body.pop("action_mode", None)
        updated = await client.patch(f"/bank-rules/{rule_id}", body)
        return result("updated", "Bank rule", updated, id=rule_id)

    @mcp.tool(annotations=destructive("Turn bank rule on or off"))
    async def set_bank_rule_active(
        rule_id: Annotated[int, Field(description="Bank rule id.")],
        active: Annotated[bool, Field(description="true turns the rule on, false off (the row's toggle).")],
    ) -> dict[str, Any]:
        """Switch a bank rule on or off (the toggle on its row of the Bank rules page)."""
        await get_bank_rule(rule_id)
        updated = await client.patch(f"/bank-rules/{rule_id}", {"is_active": active})
        return result("updated", "Bank rule", updated, id=rule_id)

    @mcp.tool(annotations=destructive("Delete bank rule"))
    async def delete_bank_rule(rule_id: Annotated[int, Field(description="Bank rule id.")]) -> dict[str, Any]:
        """Delete a bank rule; the remaining rules are renumbered from priority 1."""
        rule = await get_bank_rule(rule_id)
        await client.delete(f"/bank-rules/{rule_id}")
        return result("deleted", "Bank rule", {"id": rule_id, "name": rule.get("name")})

    @mcp.tool(annotations=destructive("Reorder bank rules"))
    async def reorder_bank_rules(
        ordered_rule_ids: Annotated[list[int], Field(description="Every rule id, in the new priority order (first = priority 1).")],
    ) -> dict[str, Any]:
        """Reorder the bank rules (drag and drop on the Bank rules page): each rule's priority becomes its position."""
        rules = await store.fetch_rows("/bank-rules", "rules")
        known = {row["id"] for row in rules}
        ids = list(ordered_rule_ids)
        if len(set(ids)) != len(ids):
            raise ToolError("'ordered_rule_ids' names a rule more than once.")
        unknown = [i for i in ids if i not in known]
        if unknown:
            raise ToolError(f"Bank rule not found: {unknown} (argument 'ordered_rule_ids').")
        missing = sorted(known - set(ids))
        if missing:
            raise ToolError(f"'ordered_rule_ids' must list every rule; missing: {missing}.")
        updated = await client.patch("/bank-rules/reorder", {"ordered_ids": ids}) or {}
        return result("reordered", "Bank rules", [{"id": r.get("id"), "name": r.get("name"), "priority": r.get("priority")}
                                                  for r in (updated.get("rules") or [])])
