from oracle_api import run


def solve(api) -> str:
    """
    Ensure the signed-in user (ID 1) has Shake Shack (store ID 4e2074d5-c8f6-49c3-a0a6-7fca8aab31b9)
    favorited, keeping the four existing favorites unchanged and no others added.
    Reactive approach: fetch current favorites, add Shake Shack if missing, remove any extra favorites.
    """

    TARGET_STORE_ID = "4e2074d5-c8f6-49c3-a0a6-7fca8aab31b9"
    # The four favorites to keep unchanged
    KEEP_STORE_IDS = {
        "a08026e6-15e2-48cc-9633-b5c6d1ecb1c2",
        "c9ca44fd-4f52-47d9-8907-21897ade11cb",
        "3d1ce4ad-27db-4461-86ad-dcaa4317de36",
        "082024f3-01a3-52a2-a69d-5d4893d34329",
    }
    EXPECTED_STORE_IDS = KEEP_STORE_IDS | {TARGET_STORE_ID}

    def get_favorites():
        resp = api.get("/api/_p/api/eatsFavorites")
        if not resp.ok:
            api.log(f"Failed to get favorites: {resp.status}")
            return []
        # The response body is {"storeUuids": [...]}, a list of store IDs favorited by the user
        store_uuids = resp.body.get("storeUuids", [])
        return store_uuids

    def add_favorite(store_uuid):
        # Add favorite for current user and store_uuid
        body = {"storeUuid": store_uuid}
        resp = api.post("/api/_p/api/createEaterFavoritesV1", body=body)
        return resp.ok

    def delete_favorite(store_uuid):
        # Delete favorite by store_uuid
        resp = api.post("/api/_p/api/deleteEaterFavoritesV1", body={"storeUuid": store_uuid})
        return resp.ok

    # Step 1: Get current favorites for user 1
    favorites = get_favorites()
    current_store_ids = set(favorites)

    # Step 2: Add Shake Shack if missing
    if TARGET_STORE_ID not in current_store_ids:
        if not add_favorite(TARGET_STORE_ID):
            # Retry once after refetching favorites
            favorites = get_favorites()
            current_store_ids = set(favorites)
            if TARGET_STORE_ID not in current_store_ids:
                return "Failed to add Shake Shack to favorites."

    # Step 3: Remove any favorites not in EXPECTED_STORE_IDS
    favorites = get_favorites()
    current_store_ids = set(favorites)
    for sid in current_store_ids:
        if sid not in EXPECTED_STORE_IDS:
            if not delete_favorite(sid):
                # Retry once after refetching favorites
                favorites = get_favorites()
                current_store_ids = set(favorites)
                if sid in current_store_ids:
                    return f"Failed to remove unexpected favorite {sid}."

    # Step 4: Verify final state matches exactly EXPECTED_STORE_IDS
    favorites = get_favorites()
    final_store_ids = set(favorites)
    if final_store_ids == EXPECTED_STORE_IDS:
        return "Shake Shack added to favorites."
    else:
        return "Favorites do not match expected set after updates."


if __name__ == "__main__":
    run(solve)
