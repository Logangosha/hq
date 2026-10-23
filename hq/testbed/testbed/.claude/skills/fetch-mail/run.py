"""fetch-mail: fails while the sample mailbox is signed out (T19: a bad login)."""
import json
import sys

job = json.load(sys.stdin)
box = (job["sources"].get("mailbox") or [{}])[0]
if not box.get("signed_in"):
    sys.exit("the sample mailbox's login is wrong (signed out)")
print(json.dumps({"summary": f"Fetched the mail for {job['inputs']['who']}: none waiting"}))
