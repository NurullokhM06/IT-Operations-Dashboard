"""
Generate realistic sample IT data for a fictional 120-person organization
("Harborview Associates") so the dashboard works out of the box.

Outputs (in ./data):
  tickets.csv          - help desk tickets (like an osTicket / GLPI export)
  assets.csv           - device inventory (like a PowerShell CIM/WMI inventory script)
  ad_users.csv         - Active Directory user audit (like Get-ADUser output)
  account_changes.csv  - onboarding / offboarding log

Replace these files with real exports from your lab - same column names - and
the dashboard picks them up automatically.

Usage:  python generate_sample_data.py
"""
import random
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

random.seed(42)
TODAY = datetime(2026, 11, 28)
OUT = Path(__file__).parent / "data"
OUT.mkdir(exist_ok=True)

DEPARTMENTS = ["Policy", "Communications", "Events", "Finance", "HR", "IT", "Legal", "Membership"]
FIRST = ["James", "Maria", "David", "Aisha", "Kevin", "Priya", "Michael", "Sofia", "Daniel", "Grace",
         "Ethan", "Olivia", "Marcus", "Hannah", "Luis", "Chloe", "Ryan", "Fatima", "Tyler", "Emily",
         "Jordan", "Nina", "Brandon", "Leah", "Andre", "Rachel", "Sam", "Megan", "Omar", "Julia"]
LAST = ["Smith", "Johnson", "Lee", "Patel", "Garcia", "Brown", "Nguyen", "Davis", "Martinez", "Wilson",
        "Clark", "Lewis", "Walker", "Hall", "Young", "King", "Wright", "Lopez", "Hill", "Green"]


def rand_date(start, end):
    return start + timedelta(seconds=random.randint(0, int((end - start).total_seconds())))


# ---------------------------------------------------------------- users
users = []
used = set()
for i in range(120):
    while True:
        f, l = random.choice(FIRST), random.choice(LAST)
        sam = (f[0] + l).lower()
        if sam not in used:
            used.add(sam)
            break
    created = rand_date(datetime(2019, 1, 1), TODAY - timedelta(days=20))
    enabled = random.random() > 0.08
    r = random.random()
    if not enabled:
        last_logon = rand_date(created, TODAY - timedelta(days=30))
    elif r < 0.12:  # stale accounts
        last_logon = rand_date(TODAY - timedelta(days=300), TODAY - timedelta(days=91))
    else:
        last_logon = rand_date(TODAY - timedelta(days=21), TODAY)
    dept = random.choice(DEPARTMENTS)
    groups = [f"GRP-{dept}", "GRP-AllStaff"]
    if dept == "IT" and random.random() < 0.6:
        groups.append("Domain Admins")
    elif random.random() < 0.02:  # admin rights outside IT -> should be flagged
        groups.append("Domain Admins")
    if not enabled and random.random() < 0.45:  # disabled but group access not removed
        pass
    elif not enabled:
        groups = []
    users.append({
        "SamAccountName": sam,
        "DisplayName": f"{f} {l}",
        "Department": dept,
        "Enabled": enabled,
        "Created": created.date().isoformat(),
        "LastLogonDate": last_logon.date().isoformat(),
        "PasswordLastSet": rand_date(max(created, TODAY - timedelta(days=200)), TODAY).date().isoformat(),
        "PasswordNeverExpires": random.random() < 0.07,
        "MemberOf": ";".join(groups),
    })
users_df = pd.DataFrame(users)
users_df.to_csv(OUT / "ad_users.csv", index=False)

# ---------------------------------------------------------------- assets
MODELS = [("Dell", "Latitude 5440", "Laptop"), ("Dell", "Latitude 7420", "Laptop"),
          ("Lenovo", "ThinkPad T14", "Laptop"), ("HP", "EliteBook 840 G8", "Laptop"),
          ("Dell", "OptiPlex 7090", "Desktop"), ("HP", "EliteDesk 800 G6", "Desktop")]
OS = [("Windows 11 23H2", 0.25), ("Windows 11 24H2", 0.5), ("Windows 10 22H2", 0.25)]
assets = []
active_users = users_df[users_df.Enabled].SamAccountName.tolist()
for i in range(135):
    make, model, kind = random.choice(MODELS)
    purchase = rand_date(datetime(2020, 6, 1), TODAY - timedelta(days=30))
    os_name = random.choices([o for o, _ in OS], [w for _, w in OS])[0]
    disk_total = random.choice([256, 512, 512, 1024])
    disk_free = round(disk_total * random.uniform(0.03, 0.65), 1)
    status = random.choices(["In Use", "In Stock", "Repair", "Retired"], [0.82, 0.1, 0.03, 0.05])[0]
    assets.append({
        "AssetTag": f"HV-{1000 + i}",
        "Hostname": f"HV-{'LT' if kind == 'Laptop' else 'DT'}-{1000 + i}",
        "Type": kind,
        "Manufacturer": make,
        "Model": model,
        "SerialNumber": "".join(random.choices("ABCDEFGHJKLMNPQRSTUVWXYZ0123456789", k=10)),
        "OS": os_name,
        "RAM_GB": random.choice([8, 16, 16, 32]),
        "DiskTotal_GB": disk_total,
        "DiskFree_GB": disk_free,
        "PurchaseDate": purchase.date().isoformat(),
        "LastSeen": rand_date(TODAY - timedelta(days=(120 if random.random() < 0.06 else 10) if status == "In Use" else 200),
                              TODAY).date().isoformat(),
        "AssignedTo": random.choice(active_users) if status == "In Use" else "",
        "Status": status,
    })
pd.DataFrame(assets).to_csv(OUT / "assets.csv", index=False)

# ---------------------------------------------------------------- tickets
CATS = {
    "Password / Account Lockout": (0.20, (0.2, 2)),
    "Software Install / Licensing": (0.15, (1, 24)),
    "Printer / Peripheral": (0.12, (0.5, 8)),
    "Network / VPN": (0.12, (0.5, 12)),
    "Email / Microsoft 365": (0.14, (0.5, 10)),
    "Hardware Failure": (0.08, (4, 72)),
    "New Hire Setup": (0.07, (2, 48)),
    "Offboarding": (0.05, (1, 24)),
    "Teams / Video Conferencing": (0.07, (0.3, 6)),
}
TECHS = ["A. Rivera", "J. Chen", "M. Okafor", "IT Intern"]
tickets = []
for i in range(640):
    cat = random.choices(list(CATS), [v[0] for v in CATS.values()])[0]
    lo, hi = CATS[cat][1]
    opened = rand_date(TODAY - timedelta(days=180), TODAY)
    # weekday bias
    while opened.weekday() >= 5 and random.random() < 0.85:
        opened -= timedelta(days=1)
    priority = random.choices(["Low", "Medium", "High", "Critical"], [0.35, 0.42, 0.18, 0.05])[0]
    hours = round(random.uniform(lo, hi) * {"Low": 1.4, "Medium": 1, "High": 0.6, "Critical": 0.35}[priority], 1)
    closed_at = opened + timedelta(hours=hours)
    status = "Closed" if closed_at < TODAY and random.random() > 0.03 else random.choice(["Open", "In Progress"])
    sla = {"Low": 72, "Medium": 24, "High": 8, "Critical": 4}[priority]
    tickets.append({
        "TicketID": f"T-{20000 + i}",
        "Opened": opened.strftime("%Y-%m-%d %H:%M"),
        "Closed": closed_at.strftime("%Y-%m-%d %H:%M") if status == "Closed" else "",
        "Status": status,
        "Category": cat,
        "Priority": priority,
        "Department": random.choice(DEPARTMENTS),
        "AssignedTech": random.choice(TECHS),
        "SLA_Hours": sla,
    })
pd.DataFrame(tickets).sort_values("Opened").to_csv(OUT / "tickets.csv", index=False)

# ---------------------------------------------------------------- account changes
changes = []
for u in users:
    created = datetime.fromisoformat(u["Created"])
    if created > TODAY - timedelta(days=365):
        changes.append({"Date": u["Created"], "Action": "Onboard", "SamAccountName": u["SamAccountName"],
                        "Department": u["Department"], "PerformedBy": random.choice(TECHS),
                        "GroupsRemoved": ""})
    if not u["Enabled"]:
        d = rand_date(max(created, TODAY - timedelta(days=365)), TODAY - timedelta(days=5))
        changes.append({"Date": d.date().isoformat(), "Action": "Offboard", "SamAccountName": u["SamAccountName"],
                        "Department": u["Department"], "PerformedBy": random.choice(TECHS),
                        "GroupsRemoved": "No" if u["MemberOf"] else "Yes"})
pd.DataFrame(changes).sort_values("Date").to_csv(OUT / "account_changes.csv", index=False)

print(f"Wrote sample data to {OUT.resolve()}")
for f in sorted(OUT.glob("*.csv")):
    print(f"  {f.name}: {len(pd.read_csv(f))} rows")
