"""Generate a large synthetic India-focused corpus for "Kaveri Commerce Pvt Ltd" (fictional).

Outputs to ./corpus: PDFs (macOS cupsfilter), DOCX (textutil), CSV, Markdown, TXT (English, Hindi,
Tamil). All figures are synthetic and deterministic so answers can be checked.
"""

import csv
import random
import subprocess
from pathlib import Path

OUT = Path(__file__).parent / "corpus"
OUT.mkdir(exist_ok=True)
rng = random.Random(2026)
NOTE = "Synthetic demo data for RAGForge testing. Kaveri Commerce Pvt Ltd is a fictional company."

STATES = {
    "Maharashtra": ["Mumbai", "Pune", "Nagpur", "Nashik"], "Karnataka": ["Bengaluru", "Mysuru", "Hubballi"],
    "Tamil Nadu": ["Chennai", "Coimbatore", "Madurai"], "Delhi": ["New Delhi"], "Uttar Pradesh": ["Lucknow", "Noida", "Kanpur", "Varanasi"],
    "Gujarat": ["Ahmedabad", "Surat", "Vadodara"], "West Bengal": ["Kolkata", "Siliguri"], "Telangana": ["Hyderabad", "Warangal"],
    "Kerala": ["Kochi", "Thiruvananthapuram", "Kozhikode"], "Rajasthan": ["Jaipur", "Jodhpur", "Udaipur"],
    "Madhya Pradesh": ["Indore", "Bhopal"], "Punjab": ["Ludhiana", "Amritsar"], "Haryana": ["Gurugram", "Faridabad"],
    "Bihar": ["Patna"], "Odisha": ["Bhubaneswar", "Cuttack"], "Andhra Pradesh": ["Visakhapatnam", "Vijayawada"],
    "Assam": ["Guwahati"], "Jharkhand": ["Ranchi"], "Chhattisgarh": ["Raipur"], "Uttarakhand": ["Dehradun"],
    "Himachal Pradesh": ["Shimla"], "Goa": ["Panaji"], "Jammu and Kashmir": ["Srinagar", "Jammu"],
    "Tripura": ["Agartala"], "Meghalaya": ["Shillong"], "Manipur": ["Imphal"], "Sikkim": ["Gangtok"], "Puducherry": ["Puducherry"],
}
# Fixed state shares of FY2025-26 GMV (top entries are checkable facts).
TOP_SHARES = {"Maharashtra": 18.4, "Karnataka": 12.1, "Tamil Nadu": 10.6, "Delhi": 9.3, "Uttar Pradesh": 8.7, "Gujarat": 7.2}


def to_pdf(name: str, text: str) -> None:
    tmp = OUT / f"{name}.tmp"
    tmp.write_text(text)
    with open(OUT / f"{name}.pdf", "wb") as fh:
        subprocess.run(["cupsfilter", "-m", "application/pdf", str(tmp)], stdout=fh, stderr=subprocess.DEVNULL, check=True)
    tmp.unlink()


def to_docx(name: str, text: str) -> None:
    tmp = OUT / f"{name}.tmp"
    tmp.write_text(text)
    subprocess.run(["textutil", "-format", "txt", "-convert", "docx", "-output", str(OUT / f"{name}.docx"), str(tmp)], check=True)
    tmp.unlink()


# ------------------------------------------------------------------ catalog (CSV, ~900 rows)
CATEGORIES = {
    "Mobiles": (["Saral", "Vega", "Nakshatra"], 6999, 89999, 18), "Laptops": (["Kalam", "Arya"], 28999, 189999, 18),
    "Sarees": (["Kanjivaram Silk", "Banarasi", "Chanderi", "Pochampally Ikat"], 899, 48999, 5),
    "Kurtas": (["Lucknowi Chikankari", "Khadi", "Block Print"], 499, 6999, 5), "Kitchen": (["Pressure Cooker", "Tawa", "Mixer Grinder"], 399, 12999, 12),
    "Groceries": (["Basmati Rice 5kg", "Toor Dal 1kg", "Cold-pressed Groundnut Oil 1L", "Masala Chai 500g"], 99, 1299, 5),
    "Ayurveda": (["Ashwagandha", "Chyawanprash", "Triphala"], 149, 1999, 12), "Books": (["NCERT Set", "UPSC Guide", "Thirukkural Commentary"], 199, 2499, 0),
}
catalog = []
with open(OUT / "kaveri_product_catalog.csv", "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["sku", "product", "category", "brand", "price_inr", "mrp_inr", "gst_rate_pct", "rating", "warehouse_city", "cod_available", "return_window_days"])
    n = 0
    for cat, (names, lo, hi, gst) in CATEGORIES.items():
        for name in names:
            for variant in range(1, 37):
                n += 1
                price = int(rng.uniform(lo, hi) // 10 * 10 + 9)
                state = rng.choice(list(STATES))
                row = [f"KV-{cat[:3].upper()}-{n:04d}", f"{name} {['Classic','Plus','Pro','Lite','Max','Utsav'][variant % 6]} {variant}", cat,
                       rng.choice(["Kaveri Basics", "Desi Loom", "Swadeshi Tech", "Annapurna", "Vedam"]), price,
                       int(price * rng.uniform(1.05, 1.6)), gst, round(rng.uniform(3.4, 4.9), 1), rng.choice(STATES[state]),
                       "no" if price > 50000 else "yes", 7 if cat in ("Mobiles", "Laptops") else 15 if cat in ("Sarees", "Kurtas") else 10]
                w.writerow(row)
                catalog.append(row)
    # Fixed, checkable flagship rows
    for row in [["KV-MOB-9001", "Saral 5G Pro", "Mobiles", "Swadeshi Tech", 18999, 22999, 18, 4.6, "Bengaluru", "yes", 7],
                ["KV-SAR-9002", "Kanjivaram Silk Utsav Gold", "Sarees", "Desi Loom", 24999, 31999, 5, 4.8, "Chennai", "yes", 15],
                ["KV-LAP-9003", "Kalam Air 14", "Laptops", "Swadeshi Tech", 54999, 64999, 18, 4.5, "Pune", "no", 7]]:
        w.writerow(row)
        catalog.append(row)

# ------------------------------------------------------------------ product buying guide (PDF, long)
guide = [NOTE, "", "KAVERI COMMERCE - PRODUCT BUYING GUIDE 2026", "",
         "Flagship: Saral 5G Pro (SKU KV-MOB-9001) costs Rs 18,999 (MRP Rs 22,999), 6.5-inch display, 5000 mAh battery, 2 years warranty, made in Noida.",
         "Flagship: Kanjivaram Silk Utsav Gold saree (SKU KV-SAR-9002) costs Rs 24,999, handwoven in Kanchipuram with pure zari; dry clean only.",
         "Flagship: Kalam Air 14 laptop (SKU KV-LAP-9003) costs Rs 54,999, 16 GB RAM, 512 GB SSD, 1.3 kg; not eligible for cash on delivery.", ""]
for row in catalog[:420]:
    sku, product, cat, brand, price, mrp, gst, rating, city, cod, ret = row
    guide.append(f"{product} ({sku}) by {brand}, category {cat}: price Rs {price} (MRP Rs {mrp}, {round((1 - price / mrp) * 100)}% off), "
                 f"GST {gst}%, rated {rating}/5, ships from {city}, cash on delivery {cod}, return window {ret} days.")
to_pdf("kaveri_product_buying_guide", "\n".join(guide))

# ------------------------------------------------------------------ warehouses (CSV)
with open(OUT / "kaveri_warehouse_network.csv", "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["warehouse_id", "city", "state", "pin_code", "area_sq_ft", "daily_capacity_orders", "same_day_delivery", "monsoon_risk"])
    i = 0
    for state, cities in STATES.items():
        for city in cities:
            for unit in range(1, 3):
                i += 1
                w.writerow([f"WH-{i:03d}", city, state, rng.randint(110001, 855117), rng.randint(40, 420) * 1000,
                            rng.randint(4, 95) * 1000, "yes" if city in ("Mumbai", "Bengaluru", "New Delhi", "Chennai", "Hyderabad", "Pune") else "no",
                            "high" if city in ("Mumbai", "Chennai", "Kochi", "Guwahati", "Kolkata") else rng.choice(["low", "medium"])])

# ------------------------------------------------------------------ state-wise monthly sales (CSV)
months = ["Apr-2025", "May-2025", "Jun-2025", "Jul-2025", "Aug-2025", "Sep-2025", "Oct-2025", "Nov-2025", "Dec-2025", "Jan-2026", "Feb-2026", "Mar-2026"]
with open(OUT / "kaveri_statewise_sales_fy2026.csv", "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["state", "month", "orders", "gmv_inr_crore", "upi_share_pct", "cod_share_pct", "avg_delivery_days"])
    for state in STATES:
        share = TOP_SHARES.get(state, rng.uniform(0.3, 3.0))
        for m in months:
            festive = 1.9 if m in ("Oct-2025", "Nov-2025") else 1.0
            gmv = 12400 * share / 100 / 12 * festive * rng.uniform(0.9, 1.1)
            upi = round(rng.uniform(58, 78), 1)
            w.writerow([state, m, int(gmv * 1e7 / 667), round(gmv, 1), upi, round(rng.uniform(8, 100 - upi - 5), 1), round(rng.uniform(1.4, 5.8), 1)])

# ------------------------------------------------------------------ annual report (PDF)
report = [NOTE, "", "KAVERI COMMERCE PVT LTD - ANNUAL REPORT FY2025-26 (April 2025 - March 2026)", "",
          "Gross merchandise value (GMV) was Rs 12,400 crore, up 31% year on year.",
          "Revenue from operations was Rs 4,860 crore. EBITDA margin was 9.2%. Net profit was Rs 212 crore, the first profitable year.",
          "Kaveri delivered 186 million orders to 19,200 PIN codes. 41% of orders came from Tier-2 and Tier-3 cities.",
          "UPI accounted for 68% of prepaid payments; cash on delivery fell to 17% of orders.",
          "Top states by GMV share: Maharashtra 18.4%, Karnataka 12.1%, Tamil Nadu 10.6%, Delhi 9.3%, Uttar Pradesh 8.7%, Gujarat 7.2%.",
          "The Diwali 'Utsav Sale' (October 2025) delivered Rs 2,150 crore GMV in 9 days, the largest event in company history.",
          "Kaveri employs 14,800 people including 9,600 delivery partners; 38% of the corporate workforce are women.",
          "FY2026-27 guidance: GMV of Rs 15,500 - 16,000 crore and expansion to 24,000 PIN codes.",
          "Board: Chairperson Dr. Meenakshi Raghavan; CEO Arjun Deshpande; CFO Farah Qureshi (all fictional)."]
for state in STATES:
    report.append(f"Segment note - {state}: {rng.randint(3, 40)} new seller partners onboarded, average delivery time {round(rng.uniform(1.5, 5.5), 1)} days, "
                  f"top category {rng.choice(list(CATEGORIES))}.")
to_pdf("kaveri_annual_report_fy2026", "\n".join(report))

# ------------------------------------------------------------------ logistics SOP (DOCX)
sop = [NOTE, "", "KAVERI LOGISTICS STANDARD OPERATING PROCEDURES (2026)", "",
       "Monsoon protocol (June to September): warehouses with high monsoon risk (Mumbai, Chennai, Kochi, Guwahati, Kolkata) move stock to raised racks 60 cm above floor level by 1 June.",
       "When the IMD issues a red alert for a city, last-mile deliveries pause and customers receive an SMS and WhatsApp update within 2 hours.",
       "Same-day delivery is offered in Mumbai, Bengaluru, New Delhi, Chennai, Hyderabad and Pune for orders placed before 12:00 noon IST.",
       "Festive peak (Navratri to Diwali): daily capacity is increased by 45% with 3,000 seasonal delivery partners.",
       "Fragile items (sarees with zari, glassware, electronics) use double-wall cartons; Kanjivaram sarees ship in moisture-proof pouches.",
       "Delivery partners are paid Rs 38 per delivery plus Rs 6 per km beyond 5 km, settled weekly via UPI every Monday."]
to_docx("kaveri_logistics_sop", "\n".join(sop))

# ------------------------------------------------------------------ returns & refunds policy (DOCX)
ret = [NOTE, "", "KAVERI RETURNS, REFUNDS AND PAYMENTS POLICY", "",
       "Return windows: mobiles and laptops 7 days (replacement only for defects); sarees and kurtas 15 days; everything else 10 days.",
       "Refunds to UPI are completed within 2 business days of pickup; to cards within 5-7 business days; COD refunds go to the Kaveri Wallet instantly or to a bank account via UPI in 2 days.",
       "Free delivery on orders of Rs 499 and above; below that a Rs 40 delivery fee applies. Cash on delivery carries a Rs 49 handling fee and is available up to Rs 50,000.",
       "Kaveri Plus membership costs Rs 999 per year and includes free delivery on all orders, early sale access and 5% back as Kaveri SuperCoins.",
       "No-cost EMI is available on orders above Rs 10,000 for 3, 6 and 9 months with partner banks.",
       "Groceries are non-returnable except for damaged or expired items reported within 48 hours."]
to_docx("kaveri_returns_refunds_policy", "\n".join(ret))

# ------------------------------------------------------------------ HR policy (PDF)
hr = [NOTE, "", "KAVERI PEOPLE POLICY 2026", "",
      "Employees get 24 days of earned leave, 12 days of sick leave and 12 company holidays per year.",
      "Company holidays 2026 include Republic Day, Holi, Ugadi/Gudi Padwa, Eid al-Fitr, Independence Day, Ganesh Chaturthi, Onam, Gandhi Jayanti, Dussehra, Diwali (2 days) and Christmas; employees may swap 2 holidays for regional festivals such as Pongal, Bihu or Durga Puja.",
      "Maternity leave is 26 weeks fully paid; paternity leave is 4 weeks.",
      "Work from home is allowed 2 days a week for corporate roles; offices are in Bengaluru (HQ), Mumbai, Gurugram and Chennai.",
      "Meal card: Rs 2,200 per month. Health insurance covers employee, spouse, children and parents up to Rs 10 lakh."]
to_pdf("kaveri_people_policy", "\n".join(hr))

# ------------------------------------------------------------------ multilingual FAQ (TXT) + UPI guide (MD)
faq = [NOTE, "", "KAVERI CUSTOMER FAQ (English / हिन्दी / தமிழ்)", "",
       "Q: How fast is a UPI refund? A: Refunds to UPI are completed within 2 business days of pickup.",
       "प्रश्न: UPI रिफंड कितने दिन में आता है? उत्तर: पिकअप के बाद 2 कार्य दिवसों में UPI पर रिफंड हो जाता है।",
       "கேள்வி: UPI திருப்பிச் செலுத்துதல் எவ்வளவு நாளில் வரும்? பதில்: பிக்கப் செய்த 2 வேலை நாட்களுக்குள் UPI-க்கு பணம் திரும்ப வரும்.",
       "Q: Is cash on delivery available? A: Yes, up to Rs 50,000 with a Rs 49 handling fee. Laptops above Rs 50,000 need prepaid payment.",
       "प्रश्न: क्या कैश ऑन डिलीवरी उपलब्ध है? उत्तर: हाँ, ₹50,000 तक, ₹49 हैंडलिंग शुल्क के साथ।",
       "கேள்வி: பணம் டெலிவரியின் போது செலுத்தலாமா? பதில்: ஆம், ₹50,000 வரை, ₹49 கட்டணத்துடன்.",
       "Q: What is the minimum order for free delivery? A: Rs 499. Kaveri Plus members get free delivery on every order.",
       "प्रश्न: मुफ्त डिलीवरी के लिए न्यूनतम ऑर्डर कितना है? उत्तर: ₹499।",
       "Q: Which languages does support speak? A: English, Hindi, Tamil, Telugu, Kannada, Marathi and Bengali; call 1800-555-0199 (toll free, 8 am to 10 pm IST)."]
(OUT / "kaveri_customer_faq_multilingual.txt").write_text("\n\n".join(faq))
(OUT / "kaveri_upi_payments_guide.md").write_text("\n".join([
    "# Kaveri UPI and payments guide", "", NOTE, "",
    "## Supported methods", "UPI (any app), RuPay/Visa/Mastercard cards, net banking, Kaveri Wallet, no-cost EMI, and cash on delivery.",
    "## UPI AutoPay", "Kaveri Plus renewals use UPI AutoPay mandates; customers get a pre-debit notification 24 hours before the Rs 999 renewal.",
    "## Failed UPI payments", "If money is debited but the order fails, the amount is auto-reversed within 48 hours. Customers can raise a ticket with the 12-digit UPI reference number (UTR).",
    "## Fraud safety", "Kaveri never asks for a UPI PIN to receive a refund. Any such request is fraud and should be reported on 1800-555-0199.",
]))

for f in sorted(OUT.iterdir()):
    print(f"{f.name:42s} {f.stat().st_size / 1024:8.1f} KB")
