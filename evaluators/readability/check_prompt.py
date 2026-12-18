"""Inspect the archived judge request with a local fixture and a mock transport."""
import argparse
import io
import json
from unittest.mock import patch

import llm_judge_v2 as judge


PROMPT_SHA256 = "5c91f0293ecf3fb45d33e941add811d9582c039aa4f71b268cc0f5d38f378b9d"
FILES = {
    "candidate.js": "function square(n) {\n  return n * n;\n}\n",
    "reference.js": "function square(value) {\n  return value * value;\n}\n",
    "obfuscated.js": "function a(b){return b*b}",
}


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--show-request", action="store_true", help="print the synthetic request body")
    args = parser.parse_args()
    prompt = judge.PROMPT.read_text(encoding="utf-8")
    require(judge.digest(prompt) == PROMPT_SHA256, "system prompt changed")

    # Synthetic data only. The historical client serializes the request and
    # validates the reply. Its HTTP call is replaced before invoke() runs.
    config = {"model": "fixture", "base_url": "https://example.invalid", "api_key": "fixture"}
    reply = {
        "summary": "Local validation fixture.",
        "dimensions": {
            name: {
                "score": i,
                "explanation": "Synthetic rating for a local test.",
                "evidence": {"file": "candidate.js", "line": 2, "quote": "return n * n"},
            }
            for i, name in enumerate(judge.DIMS, start=1)
        },
    }
    choice = {"finish_reason": "stop", "message": {"content": json.dumps(reply)}}
    response = io.BytesIO(json.dumps({"choices": [choice]}).encode())
    with patch.object(judge.urllib.request, "urlopen", return_value=response) as transport:
        result = judge.invoke(config, FILES, timeout=1)
    transport.assert_called_once()
    request = json.loads(transport.call_args.args[0].data)
    system, user = request["messages"]
    require(system == {"role": "system", "content": prompt}, "wrong system message")
    require(user["role"] == "user" and json.loads(user["content"]) == {
        "candidate.js": "1: function square(n) {\n2:   return n * n;\n3: }",
        "reference.js": "1: function square(value) {\n2:   return value * value;\n3: }",
        "obfuscated.js": "1: function a(b){return b*b}",
    }, "unexpected file labels, contents or numbering")
    require(request["temperature"] == 0 and request["response_format"] == {"type": "json_object"},
            "unexpected sampling or output format")
    require(result["value"] is not None, result["validation_error"])
    require(judge.aggregate([result["value"]], repeats=1)["overall"] == 10, "wrong total")
    citation = reply["dimensions"]["code_style"]["evidence"]
    citation["line"] = 1
    fixed, _ = judge.canonicalize_evidence(reply, FILES)
    require(fixed["dimensions"]["code_style"]["evidence"][0]["line"] == 2,
            "failed to align a unique quotation to its original line")
    citation["quote"] = "missing text"
    invalid, _ = judge.canonicalize_evidence(reply, FILES)
    try:
        judge.validate(invalid, FILES)
    except ValueError as exc:
        require("evidence quote" in str(exc), "unexpected validation error")
    else:
        raise ValueError("accepted a quote absent from the input")
    if args.show_request:
        print(json.dumps(request, indent=2))
    else:
        print("Verified system prompt SHA-256", PROMPT_SHA256)
        print("Verified three numbered files, evidence checks and aggregation offline.")


if __name__ == "__main__":
    main()
