import io, pytest
from datetime import date, datetime
from app.parsers import normalize_row, parse_amount,  parse_date, parse_file

@pytest.mark.parametrize("raw, cents",[
    ("1,234.56", 123456), ("1.234,56", 123456), ("12,50", 1250), ("1,234", 123400),
    ("1 234,56", 123456), ("(12.50)", -1250), ("$ 99", 9900), ("-5.5", -550),
    (12.5, 1250), (0, 0), ("", 0),
])
def test_parse_amount(raw, cents):
    assert parse_amount(raw) == cents
    
def test_parse_amount_rejects_garbage():
    with pytest.raises(ValueError):
        parse_amount("abc")
        
@pytest.mark.parametrize("raw", ["2026-12-25", "25.12.2026", "25/12/2026", "12/25/2026", "Dec 25, 2026",
                                 "2026-12-25 10:30:00", datetime(2026, 12, 25, 10, 30), date(2026, 12, 25)])
def test_parse_date_formats(raw):
    assert parse_date(raw) == date(2026, 12, 25)
    
def test_ambiguous_dates_are_read_day_first():
    assert parse_date("03/04/2026") == date(2026, 4, 3)
    
def test_parse_date_rejects_garbage():
    with pytest.raises(ValueError):
        parse_date("not-a-date")

def test_normalize_debit_and_credit_columns():
    assert normalize_row({"Date": "2026-01-01", "Debit": "12.50", "Credit":""})["amount_cents"] == -1250
    assert normalize_row({"Date": "2026-01-01", "Credit": "40"})["amount_cents"] == 4000
    
def test_normalize_accepts_alternative_column_names():
    r = normalize_row({"Booking date": "2026-01-01", "Memo":"Coffee", "Value": "-3,50", "Account":"Savings"})
    assert(r["description"], r["amount_cents"], r["account"]) == ("Coffee", -350, "Savings")

def test_normalize_fills_defaults_and_ignores_unknown_columns():
    r = normalize_row({"date":"2026-01-01", "amount": "5", "Colour": "blue"})
    assert r["category"] == "Uncategorized" and r["description"] == "(no description)" and r["account"] is None
    
@pytest.mark.parametrize("raw", [{"amount":"5"}, {"date": "2026-01-01"},{"date": "bad", "amount" : "5"}])
def test_normalize_rejects_unusable_rows(raw):
    with pytest.raises(ValueError):
        normalize_row(raw)
        
        
def test_long_descriptions_are_truncated():
    assert len(normalize_row({"date": "2026-01-01", "amount":"5", "description":"x" * 500})["description"]) == 255
    
def test_csv_with_semicolons_and_european_numbers():
    data = b"Date;Amount;Description\n25.12.2026;1.234,56;Salary\n"
    fmt, records, errors = parse_file("a.csv", data)
    assert records[0]["amount_cents"] == 123456 and records[0]["date"] == "2026-12-25" and errors ==[]
    
def test_csv_with_a_byte_order_mark():
    fmt, records, errors = parse_file("a.csv","\ufeffDate,Amount\n2026-01-01,5\n".encode("utf-8"))
    assert len(records) == 1 and errors == []
    
def test_xml_with_attributes():
    data = b'<root><transaction date="2026-01-01" amount="5.50" description="Tea"/></root>'
    assert parse_file("a.xml", data)[1][0]["amount_cents"] == 550
    
def test_xlsx_is_supported():
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.append(["Date", "Description", "Amount"])
    ws.append([date(2026, 1, 2), "Tea", -3.5])
    buf = io.BytesIO()
    wb.save(buf)
    fmt, records, errors = parse_file("a.xlsx", buf.getvalue())
    assert fmt == "xlsx" and records[0]["amount_cents"] == -350 and records[0]["date"] == "2026-01-02"
    
def test_bad_rows_are_reported_not_fatal_and_blank_rows_skipped():
    data = b"Date,Amount,Description\nnot-a-date,5,x\n,,\n2026-01-03,12.50,ok\n"
    fmt, records, errors = parse_file("a.csv", data)
    assert len(records) == 1 and errors == ["row 2: unrecognised date 'not-a-date'"]
    
def test_unsuported_file_type():
    with pytest.raises(ValueError):
        parse_file("notes.txt", b"hello")
        
def test_all_three_formats_give_identical_records(sample_files):
    results = {fmt: parse_file(name, data) for fmt, (name, data) in sample_files.items()}
    assert all(len(r[1]) == 11 and r[2] == [] for r in results.values())
    assert results["csv"][1] == results["xml"][1] == results["xls"][1]