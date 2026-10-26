---
name: kraken
service: Kraken
purpose: "Our Kraken account, read only: its balance and what it holds"
account: Kraken                     # the account it's signed in to (never the key)
mcp: kraken                         # HQ's own server, hq/kraken.py, as Claude Code lists it
login: "a read-only key in Windows Credential Manager (hq-kraken: Query Funds only), read only by hq/kraken.py; HQ's pages never see it"
rows: live                          # a skill reading a source behind it gets its accounts, asked now (python -m hq.kraken rows)
opens: https://pro.kraken.com
tools:                              # read · write · act. A tool not listed counts as act
  accounts:                      read
---
Real data (owner, 2026-10-25, step 23b slice 7): read only. Kraken left Plaid, whose calls for it kept failing on
Plaid's side. The key can see balances only: no trading, no withdrawals, no ledger (buys and deposits: later, with
Query Ledger Entries turned on).
