"""M-Pesa statement reader: synthetic statements in each layout we accept.

The PDFs are drawn here with reportlab to mimic Safaricom's full statement
(newest first, Paid In / Withdrawn / Balance columns, locked with a code).
Real statements are never committed to the repo.
"""

import csv
import io

import pytest

from app.imports.mpesa import StatementError, classify, parse_statement

# newest first, like the real statement. (receipt, time, details, status, paid_in, withdrawn, balance)
ROWS = [
    ("TLF9K2M4QZ", "2026-12-14 18:02:11", "Merchant Payment to 512345 - NAIVAS WESTLANDS", "COMPLETED", "", "-1,240.00", "6,733.00"),
    ("TLF8J1L3PY", "2026-12-14 09:15:40", "Customer Transfer of Funds Charge", "COMPLETED", "", "-13.00", "7,973.00"),
    ("TLF8J1L3PY", "2026-12-14 09:15:40", "Customer Transfer to 0712***678 AMINA HASSAN", "COMPLETED", "", "-2,000.00", "7,986.00"),
    ("TLE7H0K2OX", "2026-12-13 12:00:05", "Pay Bill to 888880 - KPLC PREPAID Acc. 54321", "COMPLETED", "", "-1,000.00", "9,986.00"),
    ("TLE6G9J1NW", "2026-12-12 08:30:00", "Funds received from 0722***111 - ABDI MOHAMED", "COMPLETED", "5,000.00", "", "10,986.00"),
    ("TLD5F8H0MV", "2026-12-11 19:45:12", "Customer Withdrawal At Agent Till 33445 - JUMA SHOP", "FAILED", "", "-500.00", "5,986.00"),
    ("TLD4E7G9LU", "2026-12-10 07:10:00", "Business Payment from 600100 - ACME LTD via API. Original conversation ID is AG_2026", "COMPLETED", "5,986.00", "", "5,986.00"),
]


def _pdf(rows, password=None, borders=True, signed=True):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle
    from reportlab.lib.styles import getSampleStyleSheet

    buf = io.BytesIO()
    kw = {"encrypt": password} if password else {}
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), **kw)
    data = [["Receipt No.", "Completion Time", "Details", "Transaction Status", "Paid In", "Withdrawn", "Balance"]]
    for r in rows:
        r = list(r)
        if not signed:
            r[5] = r[5].lstrip("-")
        data.append(r)
    t = Table(data)
    if borders:
        t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black)]))
    styles = getSampleStyleSheet()
    doc.build([Paragraph("M-PESA FULL STATEMENT", styles["Title"]), t])
    return buf.getvalue()


def test_locked_pdf_with_code():
    data = _pdf(ROWS, password="482913")
    with pytest.raises(StatementError, match="locked"):
        parse_statement(data, "statement.pdf")
    with pytest.raises(StatementError, match="didn't open"):
        parse_statement(data, "statement.pdf", password="000000")
    s = parse_statement(data, "statement.pdf", password="482913")
    assert s.format == "pdf" and s.skipped == 1  # the failed withdrawal
    by_ref = {t.source_ref: t for t in s.transactions}
    assert by_ref["TLF9K2M4QZ:T"].amount_cents == -124_000 and by_ref["TLF9K2M4QZ:T"].kind == "buy_goods"
    assert by_ref["TLF8J1L3PY:T"].amount_cents == -200_000 and by_ref["TLF8J1L3PY:T"].kind == "send_money"
    assert by_ref["TLF8J1L3PY:C"].amount_cents == -1_300 and by_ref["TLF8J1L3PY:C"].is_charge
    assert by_ref["TLE6G9J1NW:T"].amount_cents == 500_000 and by_ref["TLE6G9J1NW:T"].kind == "receive_money"
    assert by_ref["TLE7H0K2OX:T"].kind == "paybill"
    assert s.transactions[0].completed_at < s.transactions[-1].completed_at  # oldest first
    assert s.balance_breaks == 0  # every amount reconciles with the running balance


def test_text_only_pdf_uses_running_balance_for_signs():
    s = parse_statement(_pdf(ROWS, borders=False, signed=False), "app-statement.pdf")
    amounts = {t.source_ref: t.amount_cents for t in s.transactions}
    assert amounts["TLF9K2M4QZ:T"] == -124_000
    assert amounts["TLE6G9J1NW:T"] == 500_000
    assert amounts["TLF8J1L3PY:C"] == -1_300
    assert sum(amounts.values()) == 673_300  # equals the closing balance from an empty start


def test_org_portal_csv():
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Organization Name", "Mama Mboga Ltd"])
    w.writerow([])
    w.writerow(["Receipt No.", "Completion Time", "Initiation Time", "Details", "Transaction Status", "Paid In",
                "Withdrawn", "Balance", "Balance Confirmed", "Reason Type", "Other Party Info"])
    w.writerow(["TLA1B2C3D4", "14-12-2026 10:00:00", "14-12-2026 10:00:00", "Pay Bill from 254712***678 - JOHN K Acc. 12",
                "Completed", "1,500.00", "", "11,500.00", "true", "Pay Bill", "254712***678 - JOHN K"])
    w.writerow(["TLA1B2C3D5", "14-12-2026 11:00:00", "14-12-2026 11:00:00", "Business Pay Bill Charge",
                "Completed", "", "-7.50", "11,492.50", "true", "Pay Bill Charge", ""])
    s = parse_statement(buf.getvalue().encode(), "org.csv")
    assert s.format == "csv"
    assert [t.amount_cents for t in s.transactions] == [150_000, -750]
    assert s.transactions[0].counterparty == "254712***678 - JOHN K"
    assert s.transactions[1].is_charge


def test_org_portal_xlsx():
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Receipt No.", "Completion Time", "Details", "Transaction Status", "Paid In", "Withdrawn", "Balance"])
    ws.append(["TLA9Z8Y7X6", "2026-12-14 10:00:00", "Merchant Payment from 254700***000 - MARY", "Completed", 300, None, 300])
    buf = io.BytesIO()
    wb.save(buf)
    s = parse_statement(buf.getvalue(), "export.xlsx")
    assert s.format == "xlsx" and s.transactions[0].amount_cents == 30_000


def test_rejects_non_statements():
    with pytest.raises(StatementError):
        parse_statement(b"", "x.pdf")
    with pytest.raises(StatementError, match="Receipt"):
        parse_statement(b"date,amount\n2026-01-01,5\n", "bank.csv")
    with pytest.raises(StatementError):
        parse_statement(b"%PDF-1.4 garbage", "broken.pdf")


@pytest.mark.parametrize("details,kind", [
    ("Customer Transfer to 0712***678 AMINA HASSAN", "send_money"),
    ("Funds received from 0722***111 - ABDI MOHAMED", "receive_money"),
    ("Pay Bill Online to 247247 - Equity Paybill Account Acc. 0712", "paybill"),
    ("Merchant Payment Online to 400200 - CARREFOUR", "buy_goods"),
    ("Customer Withdrawal At Agent Till 33445 - JUMA SHOP", "withdrawal"),
    ("Deposit of Funds at Agent Till 33445 - JUMA SHOP", "deposit"),
    ("Airtime Purchase", "airtime"),
    ("OverDraft of Credit Party", "fuliza_borrow"),
    ("OD Loan Repayment to 232323 - M-PESA Overdraw", "fuliza_repay"),
    ("Pay Bill Charge", "fee"),
    ("M-Shwari Deposit", "savings"),
])
def test_classify(details, kind):
    assert classify(details)[0] == kind


def test_long_statement_over_many_pages():
    """Safaricom tables run over many pages; the header is only on the first one."""
    rows, bal = [], 0
    for n in range(120):
        bal += 10_000
        rows.append((f"TM{n:08d}", f"2026-10-{1 + n // 5:02d} {8 + n % 5:02d}:00:00",
                     f"Funds received from 0722***{n:03d} - CUSTOMER {n}", "COMPLETED", "100.00", "", f"{bal / 100:,.2f}"))
    rows.reverse()
    st = parse_statement(_pdf(rows, password="482913"), "statement.pdf", "482913")
    assert len(st.transactions) == 120 and st.balance_breaks == 0
