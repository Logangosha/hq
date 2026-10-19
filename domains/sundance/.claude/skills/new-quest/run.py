"""new-quest: one quest, marked draft. Reads the quest list to refuse a title that's taken."""
import json
import sys

job = json.load(sys.stdin)
i, quests = job["inputs"], job["sources"].get("quests", [])
if any(q.get("title", "").lower() == i["title"].lower() for q in quests):
    print(json.dumps({"errors": {"title": "already a quest"}}))
else:
    row = {"title": i["title"], "region": i["region"], "status": "draft"}
    print(json.dumps({"actions": [{"add_row": {"source": "quests", "row": row}}],
                      "summary": f"New quest: {i['title']} ({i['region']})"}))
