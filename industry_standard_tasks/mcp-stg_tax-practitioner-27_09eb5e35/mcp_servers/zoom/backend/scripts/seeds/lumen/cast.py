"""Cast of people for Lumen Academy seed data.

The single user (admin/instructor) is Sarah Mitchell at user_id=1.
Everyone else is a User row referenced by meetings, participants,
invitees, and alternative hosts.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Person:
    first_name: str
    last_name: str
    email: str
    role: str  # admin / instructor / ta / student / staff / guest

    @property
    def display_name(self) -> str:
        return f"{self.first_name} {self.last_name}"


# ---------------------------------------------------------------------------
# Admin / single user — Sarah Mitchell already exists at user_id=1.
# We update her fields in seed_lumen_academy; this entry is for reference.
# ---------------------------------------------------------------------------
SARAH = Person("Sarah", "Mitchell", "sarah.mitchell@lumenacademy.com", "admin")


# ---------------------------------------------------------------------------
# Guest instructors — appear as alternative hosts on guest lectures.
# ---------------------------------------------------------------------------
GUEST_INSTRUCTORS: list[Person] = [
    Person("David", "Brooks", "david.brooks@lumenacademy.com", "instructor"),
    Person("Emily", "Carter", "emily.carter@lumenacademy.com", "instructor"),
    Person("Christopher", "Hayes", "christopher.hayes@lumenacademy.com", "instructor"),
    Person("Olivia", "Bennett", "olivia.bennett@lumenacademy.com", "instructor"),
    Person("Andrew", "Mitchell", "andrew.mitchell@lumenacademy.com", "instructor"),
    Person("Jessica", "Parker", "jessica.parker@lumenacademy.com", "instructor"),
]

# ---------------------------------------------------------------------------
# TAs — alternative hosts on every cohort class.
# ---------------------------------------------------------------------------
TAS: list[Person] = [
    Person("Tyler", "Morgan", "tyler.morgan@lumenacademy.com", "ta"),
    Person("Hannah", "Foster", "hannah.foster@lumenacademy.com", "ta"),
    Person("Brandon", "Walsh", "brandon.walsh@lumenacademy.com", "ta"),
    Person("Megan", "Russell", "megan.russell@lumenacademy.com", "ta"),
    Person("Kevin", "Walker", "kevin.walker@lumenacademy.com", "ta"),
]

# ---------------------------------------------------------------------------
# Students by cohort. Emails use the personal-domain convention so they
# look like real signups (gmail / outlook / proton / yahoo / icloud).
# ---------------------------------------------------------------------------
FSWD_47_STUDENTS: list[Person] = [
    Person("Liam", "Anderson", "liam.anderson@gmail.com", "student"),
    Person("Noah", "Williams", "noah.williams@outlook.com", "student"),
    Person("Mason", "Davis", "mason.davis@gmail.com", "student"),
    Person("Ava", "Johnson", "ava.johnson@gmail.com", "student"),
    Person("Sophia", "Brown", "sophia.brown@protonmail.com", "student"),
    Person("Isabella", "Jones", "isabella.jones@gmail.com", "student"),
    Person("Mia", "Garcia", "mia.garcia@outlook.com", "student"),
    Person("Ethan", "Wilson", "ethan.wilson@yahoo.com", "student"),
    Person("Lucas", "Martinez", "lucas.martinez@gmail.com", "student"),
    Person("Harper", "Lewis", "harper.lewis@gmail.com", "student"),
    Person("Logan", "Clark", "logan.clark@icloud.com", "student"),
    Person("Charlotte", "Hall", "charlotte.hall@gmail.com", "student"),
    Person("Amelia", "Young", "amelia.young@outlook.com", "student"),
    Person("Benjamin", "King", "benjamin.king@gmail.com", "student"),
    Person("Henry", "Wright", "henry.wright@gmail.com", "student"),
    Person("Evelyn", "Scott", "evelyn.scott@protonmail.com", "student"),
    Person("Abigail", "Green", "abigail.green@gmail.com", "student"),
    Person("Madison", "Adams", "madison.adams@yahoo.com", "student"),
    Person("Aiden", "Baker", "aiden.baker@gmail.com", "student"),
    Person("Grace", "Nelson", "grace.nelson@gmail.com", "student"),
    Person("Jackson", "Hill", "jackson.hill@outlook.com", "student"),
    Person("Layla", "Carter", "layla.carter@gmail.com", "student"),
    Person("Owen", "Rivera", "owen.rivera@gmail.com", "student"),
    Person("Chloe", "Cooper", "chloe.cooper@icloud.com", "student"),
    Person("Daniel", "Murphy", "daniel.murphy@gmail.com", "student"),
]

FSWD_46_STUDENTS: list[Person] = [
    Person("Ella", "Reed", "ella.reed@gmail.com", "student"),
    Person("Caleb", "Bailey", "caleb.bailey@outlook.com", "student"),
    Person("Zoey", "Cox", "zoey.cox@gmail.com", "student"),
    Person("Nathan", "Howard", "nathan.howard@gmail.com", "student"),
    Person("Aria", "Ward", "aria.ward@protonmail.com", "student"),
    Person("Joseph", "Torres", "joseph.torres@gmail.com", "student"),
    Person("Lily", "Peterson", "lily.peterson@gmail.com", "student"),
    Person("Samuel", "Gray", "samuel.gray@yahoo.com", "student"),
    Person("Hazel", "Ramirez", "hazel.ramirez@gmail.com", "student"),
    Person("Levi", "James", "levi.james@gmail.com", "student"),
    Person("Stella", "Watson", "stella.watson@outlook.com", "student"),
    Person("Sebastian", "Brooks", "sebastian.brooks2@gmail.com", "student"),
    Person("Penelope", "Kelly", "penelope.kelly@gmail.com", "student"),
    Person("David", "Sanders", "david.sanders@icloud.com", "student"),
    Person("Aurora", "Price", "aurora.price@gmail.com", "student"),
    Person("Joshua", "Bennett", "joshua.bennett@gmail.com", "student"),
    Person("Eleanor", "Wood", "eleanor.wood@gmail.com", "student"),
    Person("Carter", "Barnes", "carter.barnes@outlook.com", "student"),
    Person("Hannah", "Henderson", "hannah.henderson@gmail.com", "student"),
    Person("Wyatt", "Coleman", "wyatt.coleman@gmail.com", "student"),
    Person("Violet", "Jenkins", "violet.jenkins@protonmail.com", "student"),
    Person("Julian", "Perry", "julian.perry@gmail.com", "student"),
]

DSA_12_STUDENTS: list[Person] = [
    Person("Ryan", "Powell", "ryan.powell@gmail.com", "student"),
    Person("Scarlett", "Long", "scarlett.long@gmail.com", "student"),
    Person("Leo", "Patterson", "leo.patterson@outlook.com", "student"),
    Person("Lucy", "Hughes", "lucy.hughes@gmail.com", "student"),
    Person("Hudson", "Flores", "hudson.flores@gmail.com", "student"),
    Person("Mila", "Washington", "mila.washington@gmail.com", "student"),
    Person("Asher", "Butler", "asher.butler@yahoo.com", "student"),
    Person("Riley", "Simmons", "riley.simmons@gmail.com", "student"),
    Person("Bella", "Foster2", "bella.foster@gmail.com", "student"),
    Person("Eli", "Bryant", "eli.bryant@gmail.com", "student"),
    Person("Ivy", "Russell2", "ivy.russell@gmail.com", "student"),
    Person("Christian", "Griffin", "christian.griffin@outlook.com", "student"),
    Person("Naomi", "Hayes", "naomi.hayes@protonmail.com", "student"),
    Person("Adrian", "Myers", "adrian.myers@gmail.com", "student"),
    Person("Eliana", "Ford", "eliana.ford@icloud.com", "student"),
    Person("Hunter", "Hamilton", "hunter.hamilton@gmail.com", "student"),
    Person("Maya", "Graham", "maya.graham@gmail.com", "student"),
    Person("Cameron", "Sullivan", "cameron.sullivan@gmail.com", "student"),
    Person("Skylar", "Wallace", "skylar.wallace@gmail.com", "student"),
    Person("Ezra", "Woods", "ezra.woods@outlook.com", "student"),
]

# ---------------------------------------------------------------------------
# Prospective students / external attendees (info sessions, hiring partners).
# ---------------------------------------------------------------------------
PROSPECTIVE_STUDENTS: list[Person] = [
    Person("Jordan", "Mills", "jordan.mills@gmail.com", "guest"),
    Person("Taylor", "Reeves", "taylor.reeves@gmail.com", "guest"),
    Person("Morgan", "Pierce", "morgan.pierce@gmail.com", "guest"),
    Person("Avery", "Hudson", "avery.hudson@outlook.com", "guest"),
    Person("Quinn", "Spencer", "quinn.spencer@gmail.com", "guest"),
    Person("Cameron", "Lane", "cameron.lane@gmail.com", "guest"),
    Person("Jamie", "Vaughn", "jamie.vaughn@protonmail.com", "guest"),
    Person("Drew", "Nash", "drew.nash@gmail.com", "guest"),
]

HIRING_PARTNERS: list[Person] = [
    Person("Rebecca", "Lambert", "rebecca.lambert@quantumlytics.com", "guest"),
    Person("Marcus", "Whitfield", "marcus.whitfield@aurorasoft.io", "guest"),
    Person("Diana", "Cho", "diana.cho@nimbusbank.com", "guest"),
]

LUMEN_OPS: list[Person] = [
    Person("Rachel", "Nguyen", "rachel.nguyen@lumenacademy.com", "staff"),
    Person("Ben", "Patterson", "ben.patterson@lumenacademy.com", "staff"),
]


def all_non_admin_people() -> list[Person]:
    """All Person rows we need to insert as users (excluding Sarah)."""
    return (
        GUEST_INSTRUCTORS
        + TAS
        + FSWD_47_STUDENTS
        + FSWD_46_STUDENTS
        + DSA_12_STUDENTS
        + PROSPECTIVE_STUDENTS
        + HIRING_PARTNERS
        + LUMEN_OPS
    )
