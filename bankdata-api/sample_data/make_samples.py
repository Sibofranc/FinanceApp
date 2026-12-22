"""Generates files with the extensions to simulate the data needed by the app"""
import csv, os, random, xlwt
from datetime import date

random.seed(42)
here = os.path.dirname(__file__)

spend = [("Groceries", ["REMA 1000", "Kiwi", "Coop Extra"], 20, 90),
         ("Transport", ["Ruter", "Circle K", "Bolt"], 5, 60),
         ("Dining", ["Starbucks", "Peppes Pizza", "Sushi Bar"], 8, 55),
         ("Entertainment", ["Netflix", "Spotify", "Cinema"], 8, 25),
         ("Utilities", ["Hafslund Storm", "Telenor"], 40, 120)
         ]

rows = []

for m in (10, 11, 12):
    rows.append((date(2026, m, 25), "Salary ACME AS", 38000.00, "Income"))
    rows.append((date(2026, m, 1), "Rent", -12500.00, "Housing"))
    for _ in range(18):
        cat, merchants, lo, hi = random.choice(spend)
        rows.append((date(2026, m, random.randint(2, 24)), random.choice(merchants),
                     -round(random.uniform(lo, hi), 2), cat))
        
rows.sort()

with open(os.path.join(here, "transaction.csv"), "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["Date", "Description", "Amount", "Category"])
    for d, desc, amt, cat in rows:
        w.writerow([d.isoformat(), desc, f"{amt:.2f}", cat])
        
with open(os.path.join(here, "transaction.xml"), "w") as f:
    f.write('<?xml version="1.0" encoding="UTF-8"?>\n<transaction>\n')
    for d, desc, amt, cat in rows:
        f.write(f" <transaction><date>{d.isoformat()}</date><description>{desc}</description>"
                f"<amount>{amt:.2f}</amount><category>{cat}</category></transaction>\n")
    f.write("</transaction>\n")
    
wb = xlwt.Workbook()
ws = wb.add_sheet("Transactions")
datefmt = xlwt.easyxf(num_format_str="YYYY-MM-DD")
for c, h in enumerate(["Date", "Description", "Debit", "Credit", "Category"]):
    ws.write(0, c, h)
for r, (d, desc, amt, cat) in enumerate(rows, start=1):
    ws.write(r, 0, d, datefmt)
    ws.write(r, 1, desc)
    ws.write(r, 2 if amt < 0 else 3, abs(amt))
    ws.write(r, 4, cat)
    
wb.save(os.path.join(here, "transactions.xls"))
print(len(rows), "rows written")
