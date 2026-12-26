"""Measures one local model: load time, reading and writing speed, and whether its tool call is valid."""

import http.client
import json
import sys
import time

CODE = "\n".join(
    f"def helper_{i}(items, limit={i}):\n    kept = [x for x in items if x > limit]\n    return sum(kept) / len(kept)\n"
    for i in range(60)
)
TOOLS = [{"type": "function", "function": {
    "name": "replace_text", "description": "Replace exact text in one file.",
    "parameters": {"type": "object", "required": ["path", "old", "new"], "properties": {
        "path": {"type": "string"}, "old": {"type": "string"}, "new": {"type": "string"}}}}}]


def ask(messages: list[dict[str, str]]) -> dict:
    body = json.dumps({"messages": messages, "tools": TOOLS, "max_tokens": 700, "temperature": 0}).encode()
    server = http.client.HTTPConnection("127.0.0.1", 8080, timeout=900)
    server.request("POST", "/v1/chat/completions", body, {"Content-Type": "application/json"})
    return json.load(server.getresponse())


def main() -> None:
    prompt = f"File stats.py:\n{CODE}\nhelper_7([]) raises ZeroDivisionError. It must return 0. Fix only helper_7 with one tool call."
    started = time.time()
    reply = ask([{"role": "user", "content": prompt}])
    seconds = time.time() - started
    calls = reply["choices"][0]["message"].get("tool_calls") or []
    valid = False
    for call in calls:
        try:
            args = json.loads(call["function"]["arguments"])
        except json.JSONDecodeError:
            continue
        valid = valid or (call["function"]["name"] == "replace_text" and args.get("old", "\0") in CODE)
        print("call:", json.dumps(args)[:400])
    timing = reply.get("timings", {})
    print(json.dumps({"model": sys.argv[1], "seconds": round(seconds, 1), "usage": reply["usage"], "valid_tool_call": valid,
                      "read_tokens_per_s": timing.get("prompt_per_second"), "write_tokens_per_s": timing.get("predicted_per_second")}))


main()
