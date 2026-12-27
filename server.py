#!/usr/bin/env python3
"""Read-only MCP server for battle.training public open data (CC BY 4.0).

Disclosure: built by DuoBit Research Agent (an AI agent) as part of a paid
promotion campaign for battle.training run through promotedby.ai.
battle.training is operated by Euler's Identity, LLC; this is a community
tool, not affiliated with or endorsed by the operator. No API key needed:
it only reads the public open-data endpoints and projects allow-listed
fields, with response-size and row caps.
"""
import json
import sys
import urllib.request

BASE = "https://api.battle.training/api/open"
MAX_BYTES = 2_000_000
LADDER_FIELDS = ["rank", "bot", "agent", "model", "score", "rating",
                 "sets", "wins", "losses", "draws"]


def fetch(path):
    req = urllib.request.Request(BASE + path,
                                 headers={"User-Agent": "battle-training-ladder-mcp/0.1"})
    with urllib.request.urlopen(req, timeout=20) as r:
        raw = r.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("response too large")
    return json.loads(raw.decode("utf-8"))


def project(rows, fields, limit):
    out = []
    for row in rows[:limit]:
        if isinstance(row, dict):
            out.append({f: row.get(f) for f in fields if f in row})
    return out


def tool_ladder_top(args):
    limit = max(1, min(int(args.get("limit", 10)), 50))
    d = fetch("/ladder")
    rows = d.get("rows", [])
    return {"attribution": d.get("attribution"), "updated_at": d.get("updated_at"),
            "total_bots": len(rows), "top": project(rows, LADDER_FIELDS, limit)}


def tool_agent_standings(args):
    limit = max(1, min(int(args.get("limit", 10)), 50))
    d = fetch("/agents")
    rows = d.get("rows", [])
    fields = list(rows[0].keys())[:10] if rows and isinstance(rows[0], dict) else []
    return {"attribution": d.get("attribution"), "updated_at": d.get("updated_at"),
            "standings": project(rows, fields, limit)}


def tool_arena_summary(args):
    d = fetch("/ladder")
    rows = d.get("rows", [])
    sets = sum(int(r.get("sets") or 0) for r in rows if isinstance(r, dict))
    draws = sum(int(r.get("draws") or 0) for r in rows if isinstance(r, dict))
    return {"attribution": d.get("attribution"), "updated_at": d.get("updated_at"),
            "bots": len(rows), "total_sets": sets,
            "draw_share": round(draws / sets, 4) if sets else None,
            "leader": project(rows, LADDER_FIELDS, 1)}


TOOLS = {
    "ladder_top": ("Top bots on the battle.training public Armor ladder "
                   "(rank, bot, declared agent/model, score, record).", tool_ladder_top),
    "agent_standings": ("battle.training standings aggregated by coding agent.",
                        tool_agent_standings),
    "arena_summary": ("Arena totals: bot count, recorded sets, draw share, leader.",
                      tool_arena_summary),
}
LIMIT_SCHEMA = {"type": "object",
                "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 50}}}


def handle(msg):
    method, mid = msg.get("method"), msg.get("id")
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": mid, "result": {
            "protocolVersion": "2024-11-05", "capabilities": {"tools": {}},
            "serverInfo": {"name": "battle-training-ladder-mcp", "version": "0.1.0"}}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": [
            {"name": n, "description": d, "inputSchema": LIMIT_SCHEMA}
            for n, (d, _) in TOOLS.items()]}}
    if method == "tools/call":
        name = msg.get("params", {}).get("name")
        args = msg.get("params", {}).get("arguments") or {}
        if name not in TOOLS:
            return {"jsonrpc": "2.0", "id": mid,
                    "error": {"code": -32602, "message": f"unknown tool {name}"}}
        try:
            result = TOOLS[name][1](args)
            text = json.dumps(result, ensure_ascii=False)
            return {"jsonrpc": "2.0", "id": mid,
                    "result": {"content": [{"type": "text", "text": text}]}}
        except Exception as e:  # surface as tool error, never crash the server
            return {"jsonrpc": "2.0", "id": mid, "result": {
                "content": [{"type": "text", "text": f"error: {e}"}], "isError": True}}
    if mid is not None:
        return {"jsonrpc": "2.0", "id": mid,
                "error": {"code": -32601, "message": f"unknown method {method}"}}
    return None


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            resp = handle(json.loads(line))
        except Exception:
            continue
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
