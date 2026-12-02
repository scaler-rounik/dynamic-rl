from oracle_api import run

TARGET_CATEGORY = "Medical"
TARGET_MEMBER_ID = "W123456789"

def solve(api) -> str:
    # Get current insurance cards
    resp = api.get("/api/patient/insurance-cards")
    if not resp.ok:
        return "Failed to get insurance cards"
    cards = resp.body
    # Find the Medical card
    medical_card = None
    for card in cards:
        if card.get("category") == TARGET_CATEGORY:
            medical_card = card
            break
    if medical_card is None:
        return "No Medical insurance card found"
    # Check if member_id already set correctly
    if medical_card.get("member_id") == TARGET_MEMBER_ID:
        return f"Member ID already set to {TARGET_MEMBER_ID}"
    # Update the member_id on the Medical card
    # Prepare updated cards list with the member_id set on the Medical card
    updated_cards = []
    for card in cards:
        if card.get("category") == TARGET_CATEGORY:
            updated_card = card.copy()
            updated_card["member_id"] = TARGET_MEMBER_ID
            updated_cards.append(updated_card)
        else:
            updated_cards.append(card)
    # PUT update
    put_resp = api.put("/api/patient/insurance-cards", body={"cards": updated_cards})
    if not put_resp.ok:
        # Possibly the card changed meanwhile, retry once by refetching and updating again
        resp2 = api.get("/api/patient/insurance-cards")
        if not resp2.ok:
            return "Failed to get insurance cards on retry"
        cards2 = resp2.body
        medical_card2 = None
        for card in cards2:
            if card.get("category") == TARGET_CATEGORY:
                medical_card2 = card
                break
        if medical_card2 is None:
            return "No Medical insurance card found on retry"
        if medical_card2.get("member_id") == TARGET_MEMBER_ID:
            return f"Member ID already set to {TARGET_MEMBER_ID} on retry"
        updated_cards2 = []
        for card in cards2:
            if card.get("category") == TARGET_CATEGORY:
                updated_card = card.copy()
                updated_card["member_id"] = TARGET_MEMBER_ID
                updated_cards2.append(updated_card)
            else:
                updated_cards2.append(card)
        put_resp2 = api.put("/api/patient/insurance-cards", body={"cards": updated_cards2})
        if not put_resp2.ok:
            return "Failed to update Medical insurance card member ID"
    return f"Member ID set to {TARGET_MEMBER_ID} on Medical insurance card"

if __name__ == "__main__":
    run(solve)
