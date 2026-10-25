---
name: plaid
service: Plaid
purpose: "Our banks, read only, through Plaid's free Trial (10 connections)"
account: Plaid Trial                # the team it's signed in to (never the secret)
mcp: plaid-bank                     # HQ's own server, hq/plaid.py, as Claude Code lists it
login: "keys in Windows Credential Manager (hq-plaid, and hq-plaid-item-<n> per bank), read only by hq/plaid.py; HQ's pages never see them"
link: Link a bank                   # the button on this page: Plaid's own window, where you sign in to the bank
tools:                              # read · write · act. A tool not listed counts as act
  accounts:                      read
---
Real data (owner, 2026-10-25, step 23b slice 5): read only. Plaid is asked only for transactions (balances come with
them); never a product that moves money. A removed connection doesn't give its slot back.
