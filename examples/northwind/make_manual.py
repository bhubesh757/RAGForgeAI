import csv, subprocess
from pathlib import Path
OUT = Path(__file__).parent / "corpus"
rows = list(csv.DictReader(open(OUT / "northwind_product_catalog.csv")))
L = ["Synthetic demo data for RAGForge testing. Northwind Aerial Systems is a fictional company.", "",
     "NORTHWIND PRODUCT TECHNICAL MANUAL - ALL MODELS (2026)", ""]
for r in rows:
    L += [f"MODEL {r['model']} (SKU {r['sku']})",
          f"The {r['model']} is a {r['category']} in the {r['family']} family, launched in {r['launch_year']} and currently {r['status']}. "
          f"It weighs {r['weight_kg']} kg, flies for up to {r['flight_time_min']} minutes, has a control range of {r['range_km']} km "
          f"and carries a maximum payload of {r['max_payload_kg']} kg. Its ingress protection rating is {r['ip_rating']}. List price: USD {r['price_usd']}.",
          f"Maintenance: inspect propellers every 25 flight hours, replace them every 150 hours, and recalibrate the IMU after any hard landing. "
          f"Firmware for the {r['family']} family is delivered over the air through FleetCloud.", ""]
txt = OUT / "manual.tmp"; txt.write_text("\n".join(L))
with open(OUT / "northwind_product_manual.pdf", "wb") as fh:
    subprocess.run(["cupsfilter", "-m", "application/pdf", str(txt)], stdout=fh, stderr=subprocess.DEVNULL, check=True)
txt.unlink(); print((OUT / "northwind_product_manual.pdf").stat().st_size // 1024, "KB")
