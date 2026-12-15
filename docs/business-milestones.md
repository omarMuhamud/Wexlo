# Wexlo Business milestones

Goal: 5 paying Kenyan businesses by **30 April 2027**.
Wexlo Business is an AI financial advisor for owner-run shops, not a bookkeeping clone.
Every number is computed by code from the business's own books, and every insight shows its math.
The AI explains the numbers and never moves money.

Ground rules (same as the personal app): money in integer cents, no stack, scope or data-model
change without Omar's OK, tests + commit after each step. Anything built here that helps personal
users (for example M-Pesa import) is added to the personal app too.

| # | Milestone | Target | What "done" means |
|---|-----------|--------|-------------------|
| B0 | Books | Dec 15 | ✓ Business data model, double-entry ledger, Kenyan chart of accounts, M-Pesa statement import, learned category rules |
| B1 | Gap audit | Jan 4 | One-page audit from one M-Pesa statement, plus the screens to get there |
| B2 | Daily advisor (v0) | Feb 8 | What the owner opens every day: profit, cash, debtors, forecast, pay |
| B3 | Grow (v1) | Mar 8 | Worth, debts, loan readiness, invoices and bills, eTIMS list, staff login |
| B4 | Pilots to paying | Apr 30 | Hosted, onboarding over WhatsApp, 5 businesses paying monthly |

## B1: Gap audit (Jan 4)
The free "gap audit" is the sales tool: upload a statement, get a page of findings in minutes.
- Audit numbers: sales, spending, profit and average daily profit; money out by category.
- Personal spending mixed in, and how much is still unsorted.
- M-Pesa fees and Fuliza use.
- Turnover tax: annualised turnover vs the 1.5% TOT band (KES 1m to 25m) and the KES 5m VAT line.
- Trends (once there are 2+ months): cost creep vs sales, unusual spending jumps, busiest and slowest
  weekdays, top payees and how their totals move, owner draws vs profit.
- Learned costs: owner fixes a category once, every later payment to that payee follows.
- Screens: create a business, upload a statement, review list, audit page (printable).
- Shared: M-Pesa import into the personal app.

## B2: Daily advisor, v0 (Feb 8)
- Daily profit and a "safe to take today" amount for the owner (after stock, rent and wages are set aside).
- Restock fund: how much to keep aside so stock can be bought again.
- 30-day cash forecast (needs the statement's opening balance stored: small model change, ask first).
- Cash-leak check from cash counts: gaps shown as gaps to look at, never as accusations.
- Debtors book with aging and WhatsApp reminder drafts.
- Basic payroll with salary advances (needs a new staff/pay table: ask first). Statutory payroll later.
- Weekly briefing and a business Ask tab (same grounded AI as the personal app).

## B3: Grow, v1 (Mar 8)
- Assets and debts register, business worth.
- Loan readiness summary (what a lender will look at).
- Invoices and bills; supplier payments that likely lack an eTIMS invoice.
- Staff login for cash counts.

## B4: Pilots to paying (Apr 30)
- Hosting and HTTPS (personal app deploy decision first).
- Pilot onboarding: statement in, audit out, review call over WhatsApp.
- Payment for subscriptions (to decide: M-Pesa till/paybill, manual at first).
- Target: 5 paying businesses.
