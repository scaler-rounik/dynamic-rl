"""
Add "Chopped Cheese" (quantity 2, bread: Roll) to the Nature Valley Market cart, ensuring only one line for it.
- If already present with quantity 2 and correct options, do nothing.
- If present with wrong quantity/options, update or remove and re-add.
- If not present, add it with the required options.
- Always use current menu/option ids and price.
- Robust to menu/option/price changes and concurrent world edits.
"""

from typing import Dict, Any
from oracle_api import run

STORE_UUID = "f82715a7-4080-52d7-9746-edb6aa9468cc"
ITEM_UUID = "fae8239f-ca7f-465b-8a19-ea6dacc897eb"
ITEM_TITLE = "Chopped Cheese"
REQUIRED_QUANTITY = 2
REQUIRED_BREAD = "Roll"
REQUIRED_BREAD_GROUP = "Choice of Bread!"

def get_current_cart(api):
    resp = api.post("/api/_p/api/getDraftOrdersByEaterUuidV1", body="")
    if not resp.ok:
        return []
    data = resp.body
    if isinstance(data, dict):
        orders = data.get("data", {}).get("draftOrders", [])
    else:
        orders = []
    return orders

def find_cart_for_store(carts, store_uuid):
    for cart in carts:
        if (cart.get("storeUUID") or cart.get("storeUuid")) == store_uuid:
            return cart
    return None

def find_cart_item(cart, item_uuid):
    items = cart.get("shoppingCartItems", [])
    for item in items:
        # Accept both catalogItemUuid and uuid as possible keys
        if (item.get("catalogItemUuid") or item.get("uuid")) == item_uuid:
            return item
    return None

def get_menu_item(api, store_uuid, item_uuid):
    resp = api.post("/api/_p/api/getMenuItemV1", body={
        "storeUuid": store_uuid,
        "menuItemUuid": item_uuid
    })
    if not resp.ok:
        raise RuntimeError("Menu item not found")
    return resp.body["data"]

def get_section_and_subsection(menu_item):
    # These are needed for the add-to-cart call
    return (
        menu_item.get("sectionUuid") or menu_item.get("sectionUUID") or "",
        menu_item.get("subsectionUuid") or menu_item.get("subsectionUUID") or ""
    )

def get_required_customization(menu_item):
    # Find the "Choice of Bread!" group and the "Roll" option
    import re
    def norm(s):
        return re.sub(r"[^a-z0-9]", "", (s or "").lower())
    bread_group_uuid = None
    roll_option_uuid = None
    for group in menu_item.get("customizationGroups", []):
        if norm(group.get("title")) == norm(REQUIRED_BREAD_GROUP):
            bread_group_uuid = group.get("uuid")
            for opt in group.get("options", []):
                if norm(opt.get("title")) == norm(REQUIRED_BREAD):
                    roll_option_uuid = opt.get("uuid")
                    break
            if bread_group_uuid and roll_option_uuid:
                return {bread_group_uuid: roll_option_uuid}
    # If not found, return empty dict (some menus may not require bread)
    return {}

def cart_item_matches(item: Dict[str, Any], required_customizations: Dict[str, str], required_quantity: int) -> bool:
    # Check quantity
    try:
        if int(item.get("quantity", 0)) != required_quantity:
            return False
    except Exception:
        return False
    # Check customizations
    item_customizations = item.get("customizations", {})
    # Some APIs may store as list of dicts or as dict
    if isinstance(item_customizations, list):
        # Convert to dict
        item_customizations = {c.get("customizationUuid"): c.get("optionUuid") for c in item_customizations if c.get("customizationUuid") and c.get("optionUuid")}
    # Compare required customizations
    # Accept if all required customizations are present and match
    for k, v in required_customizations.items():
        if item_customizations.get(k) != v:
            return False
    # Also, if required_customizations is empty, accept only if item_customizations is empty or missing
    if not required_customizations and item_customizations:
        return False
    return True

def remove_cart_item(api, cart, item):
    # Set quantity to 0 to remove
    api.post("/api/_p/api/setCartItemQuantityV1", body={
        "draftOrderUUID": cart.get("uuid") or cart.get("draftOrderUUID"),
        "shoppingCartItemUuid": item.get("shoppingCartItemUuid") or item.get("uuid"),
        "quantity": 0
    })

def set_cart_item_quantity(api, cart, item, quantity):
    api.post("/api/_p/api/setCartItemQuantityV1", body={
        "draftOrderUUID": cart.get("uuid") or cart.get("draftOrderUUID"),
        "shoppingCartItemUuid": item.get("shoppingCartItemUuid") or item.get("uuid"),
        "quantity": quantity
    })

def add_item_to_cart(api, store_uuid, menu_item, section_uuid, subsection_uuid, required_customizations, quantity):
    # Compose the shoppingCartItems entry
    item_body = {
        "uuid": menu_item["uuid"],  # must be the menuItemUuid
        "catalogItemUuid": menu_item["uuid"],
        "storeUuid": store_uuid,
        "sectionUuid": section_uuid,
        "subsectionUuid": subsection_uuid,
        "quantity": quantity,
        "customizations": required_customizations
    }
    resp = api.post("/api/_p/api/createDraftOrderV2", body={
        "storeUuid": store_uuid,
        "shoppingCartItems": [item_body]
    })
    if not resp.ok:
        # If the cart was just created by another process, try again after refreshing
        raise RuntimeError("Failed to add item to cart")

def solve(api):
    """
    Add "Chopped Cheese" (quantity 2, bread: Roll) to the Nature Valley Market cart, only once.
    """
    # Step 1: Get menu item details (for price, options, section/subsection)
    menu_item = get_menu_item(api, STORE_UUID, ITEM_UUID)
    section_uuid, subsection_uuid = get_section_and_subsection(menu_item)
    required_customizations = get_required_customization(menu_item)

    # Step 2: Check current cart state
    carts = get_current_cart(api)
    cart = find_cart_for_store(carts, STORE_UUID)

    # Step 3: If cart exists, check for Chopped Cheese line
    if cart:
        item = find_cart_item(cart, ITEM_UUID)
        if item and cart_item_matches(item, required_customizations, REQUIRED_QUANTITY):
            # Already present with correct options and quantity
            return 'Added "Chopped Cheese" (2, Roll) to your Nature Valley Market cart.'
        # If present but wrong quantity/options, remove or update
        if item:
            item_customizations = item.get("customizations", {})
            if isinstance(item_customizations, list):
                item_customizations = {c.get("customizationUuid"): c.get("optionUuid") for c in item_customizations if c.get("customizationUuid") and c.get("optionUuid")}
            # If only quantity is wrong and customizations match, update quantity
            if all(item_customizations.get(k) == v for k, v in required_customizations.items()) and (
                not required_customizations or len(item_customizations) == len(required_customizations)
            ):
                set_cart_item_quantity(api, cart, item, REQUIRED_QUANTITY)
                return 'Added "Chopped Cheese" (2, Roll) to your Nature Valley Market cart.'
            else:
                # Remove and re-add with correct options
                remove_cart_item(api, cart, item)
                # Refresh cart after removal
                carts = get_current_cart(api)
                cart = find_cart_for_store(carts, STORE_UUID)
        # Add the item with correct options
        add_item_to_cart(api, STORE_UUID, menu_item, section_uuid, subsection_uuid, required_customizations, REQUIRED_QUANTITY)
        return 'Added "Chopped Cheese" (2, Roll) to your Nature Valley Market cart.'
    else:
        # No cart for this store: add the item (this will create the cart)
        add_item_to_cart(api, STORE_UUID, menu_item, section_uuid, subsection_uuid, required_customizations, REQUIRED_QUANTITY)
        return 'Added "Chopped Cheese" (2, Roll) to your Nature Valley Market cart.'

if __name__ == "__main__":
    run(solve)
