from oracle_api import run

def solve(api) -> str:
    """
    Marks all notifications of the current logged-in patient user as read by simulating
    the opening of the notifications dropdown. This is done by calling the POST /api/patient/notifications/read
    endpoint, which marks all unread notifications as read and clears the unread count badge.
    The solution first checks if there are any unread notifications; if none, it does nothing.
    """
    # Get all notifications for the current user
    resp = api.get("/api/patient/notifications")
    if not resp.ok:
        return "Failed to fetch notifications"
    notifications = resp.body or []
    # Check if any notification is unread
    if any(not n.get("is_read", False) for n in notifications):
        # Mark all notifications as read by POSTing to the endpoint
        resp2 = api.post("/api/patient/notifications/read")
        if not (resp2.ok or resp2.status == 204):
            return "Failed to mark notifications as read"
    # Confirm all notifications are now read
    resp3 = api.get("/api/patient/notifications")
    if not resp3.ok:
        return "Failed to verify notifications"
    notifications_after = resp3.body or []
    if all(n.get("is_read", False) for n in notifications_after):
        return "All notifications marked as read"
    else:
        return "Some notifications remain unread"

if __name__ == "__main__":
    run(solve)
