"""
Rate the user's completed Dermatology Consultation appointment with Dr. Alejandro Rabionet, MD
(from June 1, 2026, public_id 'app_past_norating_3b81') with a 5-star rating, if not already rated.
Handles concurrent changes by re-checking the appointment before writing.
"""

def solve(api):
    TARGET_APPT_ID = "app_past_norating_3b81"
    TARGET_RATING = 5

    # Fetch the appointment details to check current rating and status
    resp = api.get(f"/api/patient/appointments/{TARGET_APPT_ID}")
    if not resp.ok:
        return "Could not find the appointment to rate."

    appt = resp.body
    # Defensive: check if already rated
    if str(appt.get("user_rating", "")).strip() == str(TARGET_RATING):
        return "Appointment already rated 5 stars."

    # Defensive: check if appointment is completed and not cancelled
    status = str(appt.get("status", "")).lower()
    if status not in ("completed", "complete"):
        return "Appointment is not completed and cannot be rated."

    # Try to rate the appointment
    put_resp = api.put(
        f"/api/patient/appointments/{TARGET_APPT_ID}/rating",
        body={"rating": TARGET_RATING}
    )
    if not put_resp.ok:
        # Re-fetch in case someone else just rated or status changed
        appt2 = api.get(f"/api/patient/appointments/{TARGET_APPT_ID}")
        if appt2.ok and str(appt2.body.get("user_rating", "")) == str(TARGET_RATING):
            return "Appointment already rated 5 stars."
        return "Could not rate the appointment (it may have been cancelled or already rated)."

    return "Rated the appointment 5 stars."

if __name__ == "__main__":
    from oracle_api import run
    run(solve)
