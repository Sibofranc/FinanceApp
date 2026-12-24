"""Reading CSV / XML / XLS/ XLSX bank exports and normalise them to one shape."""
import csv, io, re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from defusedxml import ElementTree as ET # To block XXE / entity-expansion attacks

ALIASES = {
    "date": {"date", "transaction date", "posted date", "booking date", "trans date"},
    "description": {"description", "memo", "details", "payee", "narrative", "merchant", "name"},
    "amount": {"amount", "value", "transaction amount"},
    "debit": {"debit", "withdrawal", "withdrawals", "money out"},
    "credit": {"credit", "deposit", "deposits", "money in"},
    "category": {"category"},
    "account": {"account", "account name", "account number"},
}

DATE_FORMATS = ["%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%m/%d/%Y", "%Y/%m/%d", "%d-%m-%Y", "%b %d, %Y"]

def _canon(key) -> str | None:
    """Map a column header to our standard name, or None if we don't recognise it."""
    k = str(key).strip().lower().replace("_", " ")
    for canon, names in ALIASES.items():
        if k in names:
            return canon
        
    return None

def parse_date(v) -> date:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = str(v).strip()
    for f in DATE_FORMATS:
        try:
            return datetime.strptime(s, f).date()
        except ValueError:
            pass
        
    try:
        return datetime.fromisoformat(s).date()
    except ValueError:
        raise ValueError(f"unrecognised date {s!r}")
    
def parse_amount(v) -> int:
    """Return the correct amount format. Handles 1,234.56 / 1.234,56 / 1 234,56 / (12.50) / currency symbols."""
    if isinstance(v, (int, float)):
        d = Decimal(str(v))
    else:
        s = str(v).strip()
        if s == "":
            return 0
        negative = s.startswith("(") and s.endswith(")")
        s = re.sub(r"[^\d.,\-]", "", s)
        if "," in s and "." in s:
            s = s.replace(".","").replace(",",".") if s.rfind(",") > s.rfind(".") else s.replace(",","")
        elif "," in s:
            head, _, tail = s.rpartition(",")
            s = f"{head.replace(',','')}.{tail}" if len(tail) in (1, 2) else s.replace(",","")
        
        try:
            d = Decimal(s)
        except InvalidOperation:
            raise ValueError(f"unrecognised amount {v!r}")
        
        if negative:
            d = -abs(d)
    return int((d * 100).to_integral_value())

def normalize_row(raw: dict) -> dict:
    rec = {}
    for k, v in raw.items():
        c = _canon(k)
        if c and v is not None and str(v).strip() !="":
            rec[c] = v
    if "date" not in rec:
        raise ValueError("missing date")
    if "amount" in rec:
        cents = parse_amount(rec["amount"])
    elif "debit" in rec or "credit" in rec:
        cents = parse_amount(rec.get("credit", 0)) - abs(parse_amount(rec.get("debit", 0)))
    else:
        raise ValueError("missing amount (or debit/credit)")
    
    return {
        "date": parse_date(rec["date"]).isoformat(),
        "description": str(rec.get("description", "(no description)")).strip()[:255],
        "amount_cents": cents,
        "category": str(rec.get("category", "Uncategorized")).strip()[:64] or "Uncategorized",
        "account": str(rec["account"]).strip()[:64] if "account" in rec else None,
    }
    
def read_csv(data: bytes) -> list[dict]:
    text = data.decode("utf-8-sig", errors="replace")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    return list(csv.DictReader(io.StringIO(text), dialect=dialect))

def read_xml(data: bytes) -> list[dict]:
    root = ET.fromstring(data)
    items = root.findall(".//transaction") or list(root)
    rows = []
    for el in items:
        row = dict(el.attrib)
        for child in el:
            row[child.tag] = (child.text or "").strip()
        rows.append(row)
    return rows

def read_xls(data: bytes) -> list[dict]:
    import xlrd
    
    book = xlrd.open_workbook(file_contents=data)
    sh = book.sheet_by_index(0)
    if sh.nrows < 2:
        return []
    header = [str(h) for h in sh.row_values(0)]
    rows = []
    for r in range(1, sh.nrows):
        vals = []
        for c in range(sh.ncols):
            cell = sh.cell(r, c)
            if cell.ctype == xlrd.XL_CELL_DATE:
                vals.append(xlrd.xldate_as_datetime(cell.value, book.datemode))
            else:
                vals.append(cell.value)
                
        rows.append(dict(zip(header, vals)))
    return rows

def read_xlsx(data: bytes) -> list[dict]:
    from openpyxl import load_workbook
    
    ws = load_workbook(io.BytesIO(data), read_only=True, data_only=True).active
    it = ws.iter_rows(values_only=True)
    header = [str(h) if h is not None else "" for h in next(it, [])]
    return [dict(zip(header, row)) for row in it]

READERS = {"csv": read_csv, "xml": read_xml, "xls": read_xml, "xls": read_xls, "xlsx": read_xlsx}

def parse_file(filename: str, data: bytes) -> tuple[str, list[dict], list[str]]:
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in READERS:
        raise ValueError(f"Unsupported file type .{ext}; use csv, xml, xls or xlsx")
    raw_rows = READERS[ext](data)
    records, errors = [], []
    for i, raw in enumerate(raw_rows, start=2 if ext != "xml" else 1):
        if not any(str(v).strip() for v in raw.values() if v is not None):
            continue
        try:
            records.append(normalize_row(raw))
        except ValueError as e:
            errors.append(f"row {i}: {e}")
    return ext, records, errors

