"""add-transaction: one row for transactions. Reads its inputs, returns the row; HQ checks and writes it."""
import json
import sys
from datetime import date

i = json.load(sys.stdin)["inputs"]
errors = {}
if i["amount"] is not None and i["amount"] <= 0:
    errors["amount"] = "more than 0"
if i["date"] and i["date"] > date.today().isoformat():
    errors["date"] = "can't be in the future"
if errors:
    print(json.dumps({"errors": errors}))
else:
    row = {k: i.get(k) for k in ("date", "amount", "payee", "category", "note")}
    print(json.dumps({"actions": [{"add_row": {"source": "transactions", "row": row}}],
                      "summary": f"Added: {i['payee']}, ${i['amount']:.2f}"}))
