"""Generate a synthetic multi-format corpus for "Northwind Aerial Systems" (fictional company).

Outputs to ./corpus: PDFs (via macOS cupsfilter), DOCX (via textutil), CSV, Markdown, TXT.
Every key fact is deterministic so answers can be checked.
"""

import csv
import random
import subprocess
from pathlib import Path

OUT = Path(__file__).parent / "corpus"
OUT.mkdir(exist_ok=True)
rng = random.Random(42)

DISCLAIMER = "Synthetic demo data for RAGForge testing. Northwind Aerial Systems is a fictional company.\n\n"


def to_pdf(name: str, text: str) -> None:
    txt = OUT / f"{name}.txt.tmp"
    txt.write_text(text)
    with open(OUT / f"{name}.pdf", "wb") as fh:
        subprocess.run(["cupsfilter", "-m", "application/pdf", str(txt)], stdout=fh,
                       stderr=subprocess.DEVNULL, check=True)
    txt.unlink()


def to_docx(name: str, text: str) -> None:
    txt = OUT / f"{name}.txt.tmp"
    txt.write_text(text)
    subprocess.run(["textutil", "-convert", "docx", "-output", str(OUT / f"{name}.docx"), str(txt)],
                   check=True)
    txt.unlink()


# ---------------------------------------------------------------- 1. Employee handbook (PDF)
handbook_sections = {
    "Paid time off": [
        "Full-time employees receive 27 days of paid time off (PTO) per calendar year, accrued monthly.",
        "Up to 5 unused PTO days may be carried over into the next year; carried-over days expire on March 31.",
        "Employees with more than 5 years of service receive 3 additional PTO days (30 days total).",
        "PTO requests longer than 10 consecutive working days need approval from a director.",
    ],
    "Parental leave": [
        "Primary caregivers receive 20 weeks of fully paid parental leave; secondary caregivers receive 8 weeks.",
        "Parental leave may be taken within 12 months of a birth, adoption or foster placement.",
        "A phased return of up to 4 weeks at 60% schedule and full pay is available after parental leave.",
    ],
    "Remote work": [
        "Northwind is remote-first. Employees may work from any country where Northwind has a legal entity: United States, Canada, Germany, India and Singapore.",
        "Remote employees receive a home-office stipend of USD 85 per month and a one-time equipment budget of USD 1,500.",
        "Working from a country without a Northwind entity is limited to 30 days per calendar year.",
    ],
    "Compensation and benefits": [
        "Northwind matches 401(k) contributions at 100% up to 6% of base salary (US employees).",
        "The annual learning budget is USD 2,000 per employee for courses, books and conferences.",
        "Salaries are reviewed every year in April; promotion cycles run in April and October.",
        "Health insurance premiums are covered at 95% for employees and 80% for dependents.",
    ],
    "Working hours and on-call": [
        "Core collaboration hours are 15:00 to 18:00 UTC, Monday to Thursday.",
        "Engineers on the on-call rotation receive USD 400 per on-call week plus time off in lieu for any page answered outside working hours.",
        "No meetings are scheduled on Fridays ('Focus Fridays').",
    ],
    "Code of conduct": [
        "Harassment, discrimination and retaliation are not tolerated. Reports go to conduct@northwind.example or the anonymous ethics line.",
        "Gifts from vendors above USD 100 in value must be declared to the compliance team within 5 business days.",
    ],
    "Equipment and security": [
        "Company laptops must use full-disk encryption and the managed endpoint agent.",
        "Lost or stolen devices must be reported to the security team within 1 hour.",
    ],
}
lines = [DISCLAIMER, "NORTHWIND AERIAL SYSTEMS - EMPLOYEE HANDBOOK (Edition 2026.2)\n"]
for i, (title, facts) in enumerate(handbook_sections.items(), 1):
    lines.append(f"\n{i}. {title.upper()}\n")
    for fact in facts:
        lines.append(fact)
        lines.append(
            "This policy applies to all regular employees. Questions should be directed to the People "
            "team through the HR help desk; managers are responsible for applying it consistently.")
    lines.append("")
to_pdf("northwind_employee_handbook", "\n".join(lines))

# ---------------------------------------------------------------- 2. Product catalog (CSV)
families = {
    "Falcon": ("survey drone", 2.1, 48, 18),
    "Kestrel": ("inspection drone", 1.4, 38, 9),
    "Condor": ("heavy-lift cargo drone", 14.5, 62, 35),
    "Swift": ("racing/FPV drone", 0.7, 14, 4),
    "Osprey": ("maritime patrol drone", 6.2, 95, 60),
}
products = []
with open(OUT / "northwind_product_catalog.csv", "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["sku", "model", "family", "category", "price_usd", "weight_kg", "flight_time_min",
                "range_km", "max_payload_kg", "ip_rating", "launch_year", "status"])
    for fam, (cat, wt, ft, rg) in families.items():
        for gen in range(1, 9):
            for variant in ("", " Pro", " Max"):
                mult = {"": 1.0, " Pro": 1.35, " Max": 1.8}[variant]
                model = f"{fam} {gen}{variant}"
                price = round((800 + gen * 450) * mult * (12 if fam == "Condor" else 1) / 10) * 10
                row = [f"NW-{fam[:3].upper()}-{gen}{variant.strip()[:1] or 'S'}", model, fam, cat, price,
                       round(wt * (1 + gen * 0.03) * mult, 2), int(ft + gen * 2 * mult),
                       int(rg + gen * 1.5 * mult), round(wt * 0.4 * mult * (3 if fam == 'Condor' else 1), 1),
                       "IP55" if mult < 1.5 else "IP67", 2018 + gen, "active" if gen >= 4 else "discontinued"]
                w.writerow(row)
                products.append(row)

# ---------------------------------------------------------------- 3. Security policy (DOCX)
sec = [DISCLAIMER, "NORTHWIND INFORMATION SECURITY POLICY (v7, effective 2026-07-01)\n",
       "Incident severity and response targets:",
       "SEV1 (customer-facing outage or data breach): acknowledge within 15 minutes, status page update within 30 minutes, executive notified within 1 hour.",
       "SEV2 (major degradation): acknowledge within 30 minutes, update every 2 hours.",
       "SEV3 (minor issue, workaround available): acknowledge within 4 business hours.",
       "SEV4 (cosmetic): handled in the normal backlog.",
       "",
       "Access control: production access requires hardware security keys (FIDO2). Access reviews run quarterly.",
       "Passwords must be at least 14 characters; password managers are mandatory; rotation is only required after suspected compromise.",
       "Customer data is encrypted at rest with AES-256 and in transit with TLS 1.3. Encryption keys are rotated every 90 days.",
       "Backups are taken every 6 hours and retained for 35 days; restore tests run monthly.",
       "Vendors handling customer data must hold SOC 2 Type II or ISO 27001 certification.",
       "Security awareness training is mandatory within 14 days of joining and annually afterwards.",
       "Vulnerabilities: critical findings must be fixed within 7 days, high within 30 days, medium within 90 days.",
       "The bug bounty program pays up to USD 25,000 for critical vulnerabilities."]
to_docx("northwind_security_policy", "\n".join(sec))

# ---------------------------------------------------------------- 4. Travel & expense policy (DOCX)
travel = [DISCLAIMER, "NORTHWIND TRAVEL AND EXPENSE POLICY (2026)\n",
          "Flights under 6 hours are booked in economy; flights of 6 hours or more may be booked in premium economy.",
          "Hotel limits per night: USD 220 in standard cities, USD 320 in New York, London, Zurich, Singapore and Tokyo.",
          "Meal per diem: USD 75 per day domestic, USD 95 per day international.",
          "Expenses must be submitted within 30 days with itemized receipts for anything above USD 25.",
          "Rail is preferred over flights for trips under 4 hours.",
          "Customer entertainment above USD 150 per person requires VP approval."]
to_docx("northwind_travel_expense_policy", "\n".join(travel))

# ---------------------------------------------------------------- 5. Q3 financial report (PDF)
fin = [DISCLAIMER, "NORTHWIND AERIAL SYSTEMS - Q3 FY2026 QUARTERLY BUSINESS REPORT\n",
       "Total revenue for Q3 FY2026 was USD 48.6 million, up 22% year over year.",
       "Revenue by segment: Survey (Falcon) USD 17.9M; Inspection (Kestrel) USD 11.2M; Cargo (Condor) USD 9.8M; Maritime (Osprey) USD 6.4M; Consumer/FPV (Swift) USD 3.3M.",
       "Gross margin was 58.4%. Operating expenses were USD 24.1 million. Net income was USD 3.9 million.",
       "Headcount at quarter end: 612 employees (Engineering 287, Operations 118, Sales 96, G&A 61, Support 50).",
       "Annual recurring revenue from the FleetCloud software subscription reached USD 21.3 million.",
       "The Condor 7 Max received FAA type certification in August 2026.",
       "Guidance for Q4 FY2026: revenue between USD 52 and 55 million.",
       "Top risks: battery cell supply concentration, export-control changes, and airspace regulation timelines."]
for q in range(1, 9):
    fin.append(f"\nAppendix A.{q}: Regional detail. Region {['North America','EMEA','APAC','LATAM'][q % 4]} contributed "
               f"{rng.randint(8, 31)}% of segment revenue for line {q}; backlog stood at USD {rng.randint(3, 19)}.{rng.randint(0,9)}M.")
to_pdf("northwind_q3_fy2026_report", "\n".join(fin))

# ---------------------------------------------------------------- 6. Engineering runbooks (MD)
rb = ["# Northwind engineering runbooks", "", DISCLAIMER.strip(), ""]
rb += ["## Deploying FleetCloud", "Deploys go through the `release` pipeline. Production deploys are allowed Monday to Thursday, 09:00-16:00 UTC. A deploy needs two approvals and a green canary for 20 minutes at 5% traffic.",
       "", "## Rollback", "Run `nwctl rollback --service <name> --to <version>`. Rollbacks need no approval during an active incident. Target: rollback completed within 10 minutes of the decision.",
       "", "## On-call", "The rotation is one week, handed over on Mondays at 16:00 UTC. Primary pages escalate to secondary after 10 minutes, and to the engineering manager after 25 minutes.",
       "", "## Telemetry ingestion", "Drones upload telemetry every 2 seconds over MQTT to `telemetry.northwind.example`. The ingestion SLO is 99.95% monthly availability with p99 latency under 800 ms.",
       "", "## Firmware releases", "Firmware ships in stages: 1% of the fleet for 48 hours, then 10% for 72 hours, then 100%. Any crash-rate increase above 0.2% halts the rollout automatically."]
to = rb
(OUT / "northwind_engineering_runbooks.md").write_text("\n".join(to))

# ---------------------------------------------------------------- 7. Incident postmortems (MD, many)
services = ["FleetCloud API", "Telemetry ingestion", "Flight planner", "Billing", "Firmware OTA", "Maps tiles"]
causes = ["an expired TLS certificate", "a database connection pool exhaustion", "a bad configuration push",
          "a cloud region networking event", "a memory leak in a new release", "a DNS misconfiguration"]
pm = ["# Incident postmortems 2026", "", DISCLAIMER.strip(), ""]
for n in range(1, 31):
    sev = rng.choice(["SEV1", "SEV2", "SEV2", "SEV3"])
    svc, cause = rng.choice(services), rng.choice(causes)
    dur = rng.randint(7, 240)
    pm += [f"## INC-2026-{n:03d}: {svc} {('outage' if sev == 'SEV1' else 'degradation')}",
           f"- Severity: {sev}", f"- Duration: {dur} minutes", f"- Root cause: {cause}",
           f"- Customer impact: {rng.randint(1, 40)}% of {svc} requests failed or were delayed.",
           f"- Follow-up: {rng.choice(['add alerting', 'automate certificate renewal', 'add canary checks', 'raise pool limits', 'add load tests'])} (owner: team {rng.choice(['Atlas', 'Borealis', 'Cirrus', 'Delta'])}).", ""]
(OUT / "northwind_incident_postmortems.md").write_text("\n".join(pm))

# ---------------------------------------------------------------- 8. Support FAQ (TXT)
faq = [DISCLAIMER, "NORTHWIND CUSTOMER SUPPORT FAQ\n",
       "Q: What is the warranty on Northwind drones?\nA: 2 years for hardware defects; Pro and Max models get 3 years. Batteries are covered for 12 months or 300 charge cycles, whichever comes first.",
       "Q: What is the return policy?\nA: Unused products can be returned within 30 days for a full refund. Opened products can be returned within 14 days with a 15% restocking fee.",
       "Q: How much does FleetCloud cost?\nA: FleetCloud Starter is USD 49 per drone per month, Business is USD 89 per drone per month, and Enterprise is custom priced. Annual billing gives 2 months free.",
       "Q: What are support hours?\nA: Standard support is 24/5 (Monday 00:00 to Friday 23:59 UTC). Enterprise customers get 24/7 support with a 1-hour response target for SEV1.",
       "Q: How do I reset a drone controller?\nA: Hold the power and return-to-home buttons together for 8 seconds until the LED blinks amber twice.",
       "Q: Can I fly in rain?\nA: Only IP67-rated models (all Max variants) are rated for flight in moderate rain."]
(OUT / "northwind_support_faq.txt").write_text("\n\n".join(faq))

for f in sorted(OUT.iterdir()):
    print(f"{f.name:45s} {f.stat().st_size/1024:8.1f} KB")
print("products:", len(products))
