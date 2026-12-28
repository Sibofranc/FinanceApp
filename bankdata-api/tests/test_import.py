import pytest


def test_preview_saves_nothing_until_commit(client, new_user, preview, sample_files, db_one):
    h = new_user()
    name, data = sample_files["csv"]
    p = preview(h, name, data).json()
    assert (p["total_rows"], p["new_rows"], p["duplicate_rows"], p["error_count"]) == (11, 11, 0, 0)
    assert p["total_income"] == 114000.0 and p["total_expenses"] == 38341.0
    assert len(p["sample"]) == 10
    assert db_one("SELECT COUNT(*) FROM transactions") == 0           # nothing saved yet
    r = client.post(f"/import/{p['token']}/commit", headers=h)
    assert r.json() == {"format": "csv", "imported": 11, "duplicates_skipped": 0}
    assert db_one("SELECT COUNT(*) FROM transactions") == 11


@pytest.mark.parametrize("fmt", ["csv", "xml", "xls"])
def test_every_format_gives_the_same_result(new_user, preview, sample_files, fmt):
    name, data = sample_files[fmt]
    p = preview(new_user(), name, data).json()
    assert (p["format"], p["total_rows"]) == (fmt, 11)
    assert p["total_income"] == 114000.0 and p["total_expenses"] == 38341.0


def test_identical_same_day_rows_are_both_kept(load_sample, new_user, db_one):
    load_sample(new_user())
    assert db_one("SELECT COUNT(*) FROM transactions WHERE description = 'Coffee'") == 2


def test_importing_the_same_data_again_adds_nothing_even_in_another_format(client, new_user, preview, load_sample, sample_files, db_one):
    h = new_user()
    load_sample(h, "csv")
    for fmt in ("csv", "xml", "xls"):
        name, data = sample_files[fmt]
        p = preview(h, name, data).json()
        assert (p["new_rows"], p["duplicate_rows"]) == (0, 11)
    token = preview(h, *sample_files["xls"]).json()["token"]
    assert client.post(f"/import/{token}/commit", headers=h).json()["duplicates_skipped"] == 11
    assert db_one("SELECT COUNT(*) FROM transactions") == 11


def test_another_user_importing_the_same_file_is_not_a_duplicate(new_user, load_sample, preview, sample_files):
    load_sample(new_user("alice"))
    p = preview(new_user("bob"), *sample_files["csv"]).json()
    assert p["new_rows"] == 11 and p["duplicate_rows"] == 0


def test_a_token_works_only_once(client, new_user, preview, sample_files):
    h = new_user()
    token = preview(h, *sample_files["csv"]).json()["token"]
    assert client.post(f"/import/{token}/commit", headers=h).status_code == 200
    assert client.post(f"/import/{token}/commit", headers=h).status_code == 404


def test_a_token_only_works_for_the_user_who_made_it(client, new_user, preview, sample_files, db_one):
    alice, bob = new_user("alice"), new_user("bob")
    token = preview(alice, *sample_files["csv"]).json()["token"]
    assert client.post(f"/import/{token}/commit", headers=bob).status_code == 404
    assert client.delete(f"/import/{token}", headers=bob).status_code == 204       # no effect...
    assert db_one("SELECT COUNT(*) FROM import_staging") == 1                       # ...preview still there
    assert client.post(f"/import/{token}/commit", headers=alice).status_code == 200


def test_discard_removes_the_preview(client, new_user, preview, sample_files, db_one):
    h = new_user()
    token = preview(h, *sample_files["csv"]).json()["token"]
    assert client.delete(f"/import/{token}", headers=h).status_code == 204
    assert db_one("SELECT COUNT(*) FROM import_staging") == 0
    assert client.post(f"/import/{token}/commit", headers=h).status_code == 404


def test_bad_rows_are_reported_and_good_rows_still_import(client, new_user, preview, db_one):
    h = new_user()
    p = preview(h, "x.csv", b"Date,Amount,Description\nnot-a-date,5,x\n2026-01-03,12.50,ok\n").json()
    assert (p["total_rows"], p["error_count"]) == (1, 1)
    assert p["errors"] == ["row 2: unrecognised date 'not-a-date'"]
    assert client.post(f"/import/{p['token']}/commit", headers=h).json()["imported"] == 1


def test_account_name_is_used_and_created(client, new_user, preview, sample_files, db_one):
    h = new_user()
    token = preview(h, *sample_files["csv"], account="Savings").json()["token"]
    client.post(f"/import/{token}/commit", headers=h)
    assert db_one("SELECT COUNT(*) FROM accounts WHERE name = 'Savings'") == 1


def test_rejects_unsupported_file_types(new_user, preview):
    assert preview(new_user(), "x.exe", b"abc").status_code == 400


def test_rejects_malicious_xml(new_user, preview):
    xxe = (b'<?xml version="1.0"?><!DOCTYPE a [<!ENTITY x SYSTEM "file:///etc/passwd">]>'
           b'<t><transaction><date>2026-01-01</date><amount>1</amount><description>&x;</description></transaction></t>')
    assert preview(new_user(), "x.xml", xxe).status_code == 400


def test_rejects_corrupt_spreadsheets(new_user, preview):
    assert preview(new_user(), "x.xls", b"this is not an excel file").status_code == 400


def test_rejects_files_over_5_mb(new_user, preview):
    assert preview(new_user(), "x.csv", b"a" * (5 * 1024 * 1024 + 10)).status_code == 413