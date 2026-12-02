"""Static destination catalogs for global search ("Jump to" and "Reports").

Every href below points at a route that renders a real component. Several
top-level paths in this app are heading-only stubs (/statements, /time,
/tax/sales, ...) whose working implementation lives under /app/*; those are
mapped to the working route so a search result never opens a blank page.
Entries with no working destination at all are omitted rather than shipped as
dead links — as are QBO's marketing/upsell destinations, which have no
equivalent here.
"""

from typing import Literal

JumpKind = Literal["link", "create"]

# (label, href, kind) — `create` renders a "+" icon instead of the link icon.
JUMP_TO_CATALOG: list[tuple[str, str, JumpKind]] = [
    # Sales / customers
    ("Invoices", "/invoices", "link"),
    ("Create invoice", "/app/invoice", "create"),
    ("Recurring invoices", "/app/invoices?filter=recurring", "link"),
    ("Estimates", "/app/sales?saleType=estimates", "link"),
    ("Create estimate", "/app/estimate", "create"),
    ("Sales transactions", "/app/sales", "link"),
    ("Sales receipts", "/app/sales?saleType=sales_receipts", "link"),
    ("Create sales receipt", "/app/salesreceipt", "create"),
    ("Credit memos", "/app/sales?saleType=credit_memos", "link"),
    ("Create credit memo", "/app/creditmemo", "create"),
    ("Refund receipts", "/app/sales?saleType=money_received", "link"),
    ("Create refund receipt", "/app/refundreceipt", "create"),
    ("Receive payment", "/app/recvpayment", "create"),
    ("Customers", "/app/customers", "link"),
    ("Customer Hub overview", "/customers/overview", "link"),
    ("Appointments", "/app/appointments", "link"),
    ("Products and services", "/items", "link"),
    # Expenses / vendors
    ("Bills", "/bills", "link"),
    ("Bills (Unpaid)", "/bills?status=unpaid", "link"),
    ("Create bill", "/expenses-bills/bill", "create"),
    ("Bill payments", "/app/billpayment", "link"),
    ("Expense transactions", "/expenses", "link"),
    ("Create expense", "/expenses-bills/expense", "create"),
    ("Vendors", "/app/vendors", "link"),
    ("Contractors", "/app/contractors", "link"),
    ("Pay contractors", "/team/contractors/pay", "link"),
    ("Write check", "/app/check", "create"),
    ("Purchase orders", "/inventory/purchase-orders", "link"),
    ("Bank deposit", "/app/paymentsdeposits", "create"),
    # Accounting / banking
    ("Chart of accounts", "/accounting/chart-of-accounts", "link"),
    ("Bank transactions", "/app/banking", "link"),
    ("Reconcile", "/app/reconcile", "link"),
    ("Bank rules", "/app/olbrules", "link"),
    ("Recurring transactions", "/accounting/recurring", "link"),
    ("Registers", "/app/register", "link"),
    ("Categories", "/categories", "link"),
    # Inventory
    ("Inventory overview", "/inventory/overview", "link"),
    ("Inventory items", "/inventory/inventory", "link"),
    ("Sales orders", "/inventory/sales-orders", "link"),
    ("Item receipts", "/inventory/item-receipts", "link"),
    ("Inventory quantity adjustment", "/inventory_quantity_adj", "create"),
    ("Shipping labels", "/inventory/shipping", "link"),
    # Team / time
    ("Employees", "/team/employees", "link"),
    ("Time entries", "/app/timeactivity", "link"),
    # Tax / other
]

# (label, href)
REPORT_CATALOG: list[tuple[str, str]] = [
    ("Contractor Payments", "/team/contractors/payments-report"),
]
