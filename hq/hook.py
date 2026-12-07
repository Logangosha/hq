"""The permission hook (check_permission, P6). Claude Code runs it in a domain's folder:
at session start it hands the agent its access card; before every tool call it checks the call against the card.
A denial is recorded and shows in the domain's History. A session with no HQ agent (plain Claude Code) is left alone."""
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from hq.access import HQ_ASK_AGENT, HQ_LOOK, HQ_OFFER_NEW, HQ_OFFER_SAVE, HQ_READ_CHAT, HQ_RUN_SKILL, HQ_RUN_STEPS, HQ_START_WORKFLOW, NO_REACH, READS, card, card_note, check, norm, own_card_file, target_of  # noqa: E402
from hq.domains import load_domains  # noqa: E402
from hq.parts import load_agents  # noqa: E402
from hq.record import write_run  # noqa: E402


def main() -> None:
    event = json.loads(sys.stdin.buffer.read().decode("utf-8") or "{}")
    cwd = event.get("cwd") or os.getcwd()
    here = norm(Path(os.environ.get("CLAUDE_PROJECT_DIR") or cwd))
    name = os.environ.get("CLAUDE_CODE_AGENT") or event.get("agent_type")  # the session's agent, also inside its helpers
    if not name:
        return  # plain Claude Code (e.g. building HQ in its own folder): left alone, even if HQ's files can't be read
    domain = next((d for d in load_domains() if norm(d["folder"]) == here), None)
    agent = next((a for a in load_agents(domain) if a["name"] == name), None) if domain else None
    if agent is None:
        return
    c = card(domain, agent)
    if event.get("hook_event_name") == "UserPromptSubmit":
        told = decisions_note(str(event.get("session_id") or ""))
        from hq.offers import heard, news  # step 2d: what you decided in its Save trays
        guide = heard(str(event.get("session_id") or ""), event.get("prompt"))  # Teach HQ: your Start, and step 1's guide
        tray = news(str(event.get("session_id") or ""))
        from hq.terminal import news as term_news  # terminal (3c): what you chose on its cards
        tray = " ".join(filter(None, [tray, term_news(str(event.get("session_id") or "")).removeprefix("HQ: ")]))
        told = " ".join(filter(None, [told, ("HQ: " + tray) if tray else "", ("HQ: " + guide) if guide else ""]))
        if os.environ.get("HQ_CHAT"):  # HQ's chat page, not a terminal: how to format, with every message (owner, 2026-11-18)
            from hq.chat import FORMAT_NOTE, full_note
            from hq.pairs import news as pair_news  # pick one of two (HQ learns piece 5)
            told = " ".join(filter(None, [told, FORMAT_NOTE, full_note(event.get("transcript_path")), pair_news(str(event.get("session_id") or ""))]))  # 12e-8i: getting full
        if told:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": told}}))
        return
    if event.get("hook_event_name") == "SessionStart":
        if os.environ.get("HQ_CARD_IN_PROMPT"):  # a chat or an ask: HQ put the card in its instructions, no 10,000 limit (owner, 2026-11-25)
            return
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": card_note(c)}}))
        return
    tool, args = event.get("tool_name", ""), event.get("tool_input") or {}
    if event.get("hook_event_name") in ("PostToolUse", "PostToolUseFailure") and c.get("pc"):  # 3c-1b: a step of a card ended
        from hq.terminal import after
        after(str(event.get("session_id") or ""), tool, args, event["hook_event_name"] == "PostToolUse",
              os.environ.get("HQ_ASKED_IN") or "", f"{domain['name']}/{agent['name']}")
    if event.get("hook_event_name") == "PostToolUseFailure":
        return
    if event.get("hook_event_name") == "PostToolUse":
        if tool == "AskUserQuestion":
            first_ask_answered(domain, agent, c, str(event.get("session_id") or ""), args, event.get("tool_response"))
        return
    if tool == HQ_RUN_SKILL and not args.get("skill") and args.get("name"):  # a model often calls it name: take that too
        args = {"skill": args["name"]} | {k: v for k, v in args.items() if k != "name"}
    if tool == "AskUserQuestion" and args.get("answers"):  # 19b: answers are the person's, picked in the terminal
        deny("AskUserQuestion's answers are the person's: leave answers out and let them pick")
        return
    reason = None if own_card_file(tool, args, cwd, c, str(event.get("session_id") or "")) else check(c, tool, args, cwd)
    if reason and c.get("builds"):  # a build run's copy is its builder's own while its step works (2b-2); nothing outside it
        from hq.copies import allows
        if allows(str(event.get("session_id") or ""), tool, args, cwd):
            reason = None
    from hq.terminal import gate, held
    if reason is None and c.get("pc") and held(tool):  # terminal (3c): a command or a write only after your Run it on its card
        said, why = gate(domain, agent, str(event.get("session_id") or ""), tool, args, cwd, os.environ.get("HQ_ASKED_IN") or "")  # 3c-2: asked from that chat
        if said == "deny":
            deny(why)
            return
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow",
                                                 "permissionDecisionReason": why}}))
        return
    if reason and tool in READS:  # Teach HQ 2a: after Start, the card's folder is readable in this chat, read only
        from hq.offers import teach_may_read
        if teach_may_read(str(event.get("session_id") or ""), f"{domain['name']}/{agent['name']}", norm(Path(cwd) / (args.get(READS[tool]) or cwd))):
            reason = None
        from hq.building import may_read  # building-setup's look step: the domain's folders, read only
        if reason and may_read(str(event.get("session_id") or ""), norm(Path(cwd) / (args.get(READS[tool]) or cwd))):
            reason = None
    if reason is None and tool in (HQ_RUN_SKILL, HQ_ASK_AGENT, HQ_START_WORKFLOW, HQ_LOOK, HQ_OFFER_SAVE, HQ_OFFER_NEW, HQ_READ_CHAT, HQ_RUN_STEPS):  # stamp it, so HQ knows which agent is asking (hq/mcp.py)
        from hq.mcp import sign
        session = str(event.get("session_id") or "")
        what = (str(args.get("skill") or "") if tool == HQ_RUN_SKILL else f"ask:{args.get('agent') or ''}" if tool == HQ_ASK_AGENT
                else "look" if tool == HQ_LOOK else "offer_save" if tool == HQ_OFFER_SAVE else "offer_new" if tool == HQ_OFFER_NEW else "read_chat" if tool == HQ_READ_CHAT else "run_steps:" + (os.environ.get("HQ_ASKED_IN") or "") if tool == HQ_RUN_STEPS else f"workflow:{args.get('workflow') or ''}")
        stamp = {"agent": agent["name"], "domain": domain["name"], "session": session, **({"asked_in": os.environ.get("HQ_ASKED_IN") or ""} if tool == HQ_RUN_STEPS else {}),
                 "sig": sign(agent["name"], domain["name"], session, what)}
        from hq.asks import chat_mode
        from hq.mcp import JUNK_ASK, junk_question
        if tool == HQ_ASK_AGENT and junk_question(args.get("question")):  # no card, no first-ask for a "noop" (owner, 2026-11-25)
            deny(JUNK_ASK)
            return
        from hq.terminal import pc_ref
        if tool == HQ_ASK_AGENT and first_ask_open(domain["name"], session) and chat_mode(session) is None and not pc_ref(
                str(args.get("agent") or ""), domain["name"]) and str(args.get("agent") or "") not in (agent.get("quiet_asks") or []):
            # a chat: its card (22h); terminal's own card is its door (3c-2); an agent on quiet_asks needs none (owner, 2026-12-02)
            # The session's first ask (23b slice 19b): the agent shows you one Yes/No question (AskUserQuestion), and
            # this hook reads your answer after it (PostToolUse, below), so the answer is yours, never the agent's.
            from hq.asks import hold_first_ask, permission_question
            ref = str(args.get("agent") or "")
            hold_first_ask(session, ref, str(args.get("question") or ""))
            deny(f'first ask this session. Call AskUserQuestion once: header "Permission", question '
                 f'"{permission_question(agent["name"], ref)}", options Yes and No, nothing else, no text before it. '
                 "On Yes, call ask_agent again with the same question; on No, don't ask.")
            return
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow",
                                                 "permissionDecisionReason": "HQ: on its access card",
                                                 "updatedInput": {**args, "_hq": stamp}}}))
        return
    if reason is None:
        if tool not in NO_REACH:  # on its card: the card is the permission, so Claude Code doesn't ask again
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow",
                                                     "permissionDecisionReason": "HQ: on its access card"}}))
        return
    now = time.time()
    write_run(domain=domain["name"], kind="denial", what=agent["name"], title=reason, started_by=f"agent:{agent['name']}",
              input={"tool": tool, "target": target_of(tool, args)}, did=[], outcome=f"denied: {reason}", state="stopped",
              started=now, ended=now)
    deny(reason)


TOLD = Path(__file__).resolve().parent.parent / "data" / "told.json"  # decisions already passed on, by run ID


def decisions_note(session: str) -> str:
    """What you chose at the gates of runs this session's agent started, since it last heard (step 18a): with each
    message you type, once each; also those of an agent it asked (12c-7: advisor hears your choice on part-manager's
    change). Only the end: a Change at small-change is made by HQ in the background (step 18b), so
    the session hears OK, No, or that it couldn't be made."""
    from hq.record import ask_sessions, decided_in
    try:
        told = set(json.loads(TOLD.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        told = set()
    lines = []
    asked = [r for own in ask_sessions(session) for r in decided_in(own)]  # 12c-7: what part-manager sent for this session
    for r in decided_in(session) + asked:
        if r["id"] in told:
            continue
        d = next(d for d in r["did"] if d.get("decided"))
        choice = d["decided"]
        said = f' Their comment: "{d["comment"]}"' if d.get("comment") else ""
        does = ("it's done" if choice == "ok" else f"HQ had it remade in the background, but: {d['failed']}" if d.get("failed")
                else "nothing was written")
        lines.append(f"Run #{r['id']} ({r['what']}: {(r['input'] or {}).get('change') or r['title']}): the person chose "
                     f"{choice.upper() if choice == 'ok' else choice.capitalize()} at {d.get('gate') or 'its gate'}, so {does}.{said}")
        told.add(r["id"])
    if lines:
        TOLD.parent.mkdir(exist_ok=True)
        TOLD.write_text(json.dumps(sorted(told)), encoding="utf-8")
    return "HQ: since your last turn, " + " ".join(lines) if lines else ""


def first_ask_answered(domain: dict, agent: dict, c: dict, session: str, args: dict, response) -> None:
    """After the session's permission question: your Yes or No, as Claude Code wrote it, recorded at first-ask."""
    from hq.asks import answers_in, held_first_ask, ok_in_session, permission_question
    if not first_ask_open(domain["name"], session):
        return
    got = answers_in(args, response)
    for ref in c["agents"]:
        said = got.get(permission_question(agent["name"], ref), "").strip().lower()
        if said in ("yes", "no"):
            held = held_first_ask(session)
            ok_in_session(domain["name"], agent["name"], ref, held.get("question", ""), session, "ok" if said == "yes" else "no")
            return


def first_ask_open(home: str, session: str) -> bool:
    """True while nothing has been decided at first-ask for this session (no OK, no No, nothing waiting in HQ)."""
    from hq.asks import first_ask
    return first_ask(home, session)[0] is None


def deny(reason: str) -> None:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": f"HQ: {reason}"}}))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # a check that can't run never lets a call through
        deny(f"HQ's permission check failed ({type(e).__name__}: {e}); nothing was done")
