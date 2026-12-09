"""Stop hook: nudge Claude to save session knowledge before it goes idle.

Fires on every Stop event, but only acts in sessions that ran /work-on-feature
or /update-knowledge, and only after real work has happened since knowledge
files were last written. It then blocks the stop once, asking Claude to update
the status file's "Where we left off" block (and any other knowledge) following
the update-knowledge skill, or to say there is nothing to save.

Settings (environment variables):
  KNOWLEDGE_HOOK_MODE      block (default): Claude does the save itself.
                           remind: only show you a message; Claude isn't asked.
                           off: do nothing.
  KNOWLEDGE_HOOK_PROMPTS   prompts since the last save before nudging (default 3)
  KNOWLEDGE_HOOK_TOOLS     tool calls since the last save before nudging (default 15)

Install: add to ~/.claude/settings.json
  "hooks": {"Stop": [{"hooks": [{"type": "command",
     "command": "python -I ~/.claude/skills/update-knowledge/hooks/knowledge-stop-hook.py"}]}]}
"""
import json
import os
import re
import sys
import tempfile

KNOWLEDGE = re.compile(
    r"(^|/)(memory/[^/]+\.md|features/[^/]+/(status|decisions|research|open-questions|project-status)\.md)$",
    re.I,
)
BUILTIN_MEMORY = re.compile(r"/\.claude/projects/[^/]+/memory/", re.I)
SKILL_CMD = re.compile(r"<command-name>/?(work-on-feature|update-knowledge)</command-name>")


def has_knowledge_dir(cwd, levels=4):
    """True if cwd or a parent (up to `levels` up) holds a knowledge store:
    memory/project-status.md, or a features/<name>/status.md."""
    d = os.path.abspath(cwd)
    for _ in range(levels):
        if os.path.isfile(os.path.join(d, "memory", "project-status.md")):
            return True
        feats = os.path.join(d, "features")
        if os.path.isdir(feats):
            try:
                if any(os.path.isfile(os.path.join(feats, n, "status.md")) for n in os.listdir(feats)):
                    return True
            except OSError:
                pass
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    return False


def main():
    mode = os.environ.get("KNOWLEDGE_HOOK_MODE", "block").lower()
    if mode == "off":
        return
    try:
        event = json.load(sys.stdin)
    except Exception:
        return
    if event.get("stop_hook_active"):
        return  # we already nudged in this stop cycle; never loop
    path = event.get("transcript_path")
    if not path or not os.path.exists(path):
        return

    min_prompts = int(os.environ.get("KNOWLEDGE_HOOK_PROMPTS", "3"))
    min_tools = int(os.environ.get("KNOWLEDGE_HOOK_TOOLS", "15"))

    managed = False
    prompts = tools = 0  # counted since the last knowledge save
    with open(path, encoding="utf-8") as f:
        for line in f:
            if '"isSidechain":true' in line:
                continue
            is_user = '"type":"user"' in line
            if not is_user and '"tool_use"' not in line:
                continue
            try:
                d = json.loads(line)
            except Exception:
                continue
            content = (d.get("message") or {}).get("content")
            if d.get("type") == "user" and not d.get("isMeta"):
                text = content if isinstance(content, str) else ""
                if isinstance(content, list):
                    if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
                        continue
                    text = " ".join(b.get("text", "") for b in content if isinstance(b, dict))
                m = SKILL_CMD.search(text)
                if m:
                    managed = True
                    if m.group(1) == "update-knowledge":
                        prompts = tools = 0
                        continue
                if text and not text.startswith("<local-command") and "Caveat:" not in text[:40]:
                    prompts += 1
            elif d.get("type") == "assistant" and isinstance(content, list):
                for b in content:
                    if not isinstance(b, dict) or b.get("type") != "tool_use":
                        continue
                    fp = str((b.get("input") or {}).get("file_path") or "").replace("\\", "/")
                    if b.get("name") in ("Edit", "Write", "MultiEdit") and KNOWLEDGE.search(fp) \
                            and not BUILTIN_MEMORY.search(fp):
                        prompts = tools = 0  # knowledge was just saved
                    else:
                        tools += 1

    managed = managed or has_knowledge_dir(event.get("cwd") or os.getcwd())
    if os.environ.get("KNOWLEDGE_HOOK_DEBUG"):
        print(f"managed={managed} prompts={prompts} tools={tools}", file=sys.stderr)
    if not managed or prompts < min_prompts or tools < min_tools:
        return

    # Throttle: don't nudge twice for the same stretch of work.
    state_dir = os.path.join(tempfile.gettempdir(), "knowledge-stop-hook")
    os.makedirs(state_dir, exist_ok=True)
    state = os.path.join(state_dir, (event.get("session_id") or "unknown") + ".json")
    try:
        last = json.load(open(state))
    except Exception:
        last = {}
    if last.get("prompts") is not None and prompts - last["prompts"] < min_prompts and prompts >= last["prompts"]:
        return
    json.dump({"prompts": prompts, "tools": tools}, open(state, "w"))
    try:  # log each nudge, so its usefulness can be reviewed later
        from datetime import datetime
        with open(os.path.join(os.path.expanduser("~"), ".claude", "knowledge-stop-hook.log"), "a", encoding="utf-8") as log:
            log.write(f"{datetime.now().isoformat(timespec='seconds')}\t{mode}\t{event.get('session_id')}\t"
                      f"{event.get('cwd')}\tprompts={prompts}\ttools={tools}\n")
    except OSError:
        pass

    if mode == "remind":
        print(json.dumps({"systemMessage":
            f"Knowledge check: {prompts} prompts and {tools} tool calls since the knowledge files "
            f"were last updated. Consider /update-knowledge."}))
        return

    print(json.dumps({"decision": "block", "reason": (
        f"Knowledge check (Stop hook): {prompts} prompts and {tools} tool calls since the knowledge "
        "files were last updated. If this work produced a decision, a confirmed finding, a new open "
        "question, or changed where things stand, save it now: update the active feature's status file "
        "(its `## Where we left off` block and frontmatter) and any other knowledge file, following the "
        "update-knowledge skill's rules. Use the Edit tool only, in one batch, without re-reading files "
        "already in context. Then reply in one line saying what you saved. If nothing is worth saving, "
        "reply only 'Nothing new to save.' Don't repeat your previous answer."
    )}))


if __name__ == "__main__":
    main()
