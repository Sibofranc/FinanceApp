from app.parsers import parse_file

for name in ("transaction.csv", "transaction.xml", "transactions.xls"):
    with open(f"sample_data/{name}", "rb") as f:
        fmt, records, errors = parse_file(name, f.read())
    print(f"{name}: {fmt}, {len(records)} rows, {len(errors)} errors")
    print("     first", records[0])
    
messy = b"Date;Amount;Description\n25.12.2026;1.234,56;Salary\nnot-a-date;5;x\n"
fmt, records, errors = parse_file("messy.csv", messy)
print("\nmessy:", records, errors)