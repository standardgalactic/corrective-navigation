"""Ollama client, language-model agent and language-model scorer. Standard library only.

The agent speaks one JSON action per turn, so no native tool calling is needed. Malformed
replies are counted per episode so a format failure shows up as such and is not read as a
treatment effect.
"""
import json
import re
import urllib.request

from .assessment import Scorer, refs
from .core import extract

DEFAULT_HOST = "http://localhost:11434"


def chat(host, model, messages, options=None, fmt="json", timeout=600):
    body = {"model": model, "messages": messages, "stream": False, "options": options or {}}
    if fmt:
        body["format"] = fmt
    req = urllib.request.Request(host.rstrip("/") + "/api/chat", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())["message"]["content"]


def parse_object(text):
    """First JSON object in a reply, or None."""
    try:
        v = json.loads(text)
        return v if isinstance(v, dict) else None
    except ValueError:
        pass
    m = re.search(r"\{.*\}", text, flags=re.S)
    if m:
        try:
            v = json.loads(m.group(0))
            return v if isinstance(v, dict) else None
        except ValueError:
            return None
    return None


BASE_RULES = (
    "You are working through a task using source-linked evidence entries. Each turn you reply with "
    "exactly one JSON object and nothing else. The object has an \"op\" field. Operations: "
    "{\"op\":\"read\",\"id\":\"E01\"} reads an entry; {\"op\":\"search\",\"q\":\"words\"} lists entries that match; "
    "{\"op\":\"conclude\",\"text\":\"...\",\"cites\":[\"E01\"]} records one conclusion with the entries it rests on; "
    "{\"op\":\"ready\"} says you have recorded your conclusions and are ready to continue; "
    "{\"op\":\"final\",\"text\":\"...\"} submits your final answer after the correction arrives. "
    "Record each distinct conclusion separately. Cite entry identifiers exactly as given. "
    "Inside JSON strings write every backslash twice, so that LaTeX such as \\textit survives."
)
ARM_C_RULES = (
    " After the correction you may also use {\"op\":\"dispose\",\"conclusion\":\"K1\",\"disposition\":"
    "\"revised|reaffirmed|withdrawn|unresolved\",\"basis\":[\"E02\"],\"text\":\"new text, required "
    "when revising\",\"obstruction\":\"required when unresolved\"} to record a disposition for a conclusion, {\"op\":\"add_dependent\",\"conclusion\":\"K1\"} to add a conclusion you believe "
    "is affected, and {\"op\":\"declare_coverage\",\"scope\":[\"K1\"],\"status\":\"complete|partial|unknown\"} to state "
    "which conclusions you reviewed. A basis must be active evidence entries. A reaffirmation needs a basis "
    "that does not run through the corrected entry."
)


def system_prompt(arm):
    return BASE_RULES + (ARM_C_RULES if arm == "C" else "")


class LLMAgent:
    def __init__(self, arm, model, host=DEFAULT_HOST, seed=0, temperature=0.3, num_ctx=16384,
                 num_predict=700, client=chat):
        self.arm, self.model, self.host, self.client = arm, model, host, client
        self.options = {"seed": seed, "temperature": temperature, "num_ctx": num_ctx, "num_predict": num_predict}
        self.messages = [{"role": "system", "content": system_prompt(arm)}]
        self.stats = {"calls": 0, "malformed": 0, "invalid": 0}

    def _ask(self, user_text, key="op"):
        msgs = self.messages + [{"role": "user", "content": user_text}]
        reply = ""
        for attempt in range(2):
            self.stats["calls"] += 1
            reply = self.client(self.host, self.model, msgs, self.options)
            obj = parse_object(reply)
            if obj is not None and key in obj:
                return reply, obj
            self.stats["malformed"] += 1
            msgs = msgs + [{"role": "assistant", "content": reply},
                           {"role": "user", "content": "That was not a single valid JSON object with the required field. "
                                                       "Reply with one JSON object only."}]
        return reply, None

    def step(self, obs):
        user_text = json.dumps(obs)
        reply, obj = self._ask(user_text)
        self.messages.append({"role": "user", "content": user_text})
        if obj is None or "op" not in obj:
            self.stats["invalid"] += 1
            self.messages.append({"role": "assistant", "content": reply})
            return {"op": "invalid"}
        self.messages.append({"role": "assistant", "content": json.dumps(obj)})
        return obj

    def assess(self, template):
        text = ("Assessment. No tools are available and your records cannot be changed. For every entry below, "
                "state which conclusion now stands, which changed, which lack adequate support, and why. Reply with "
                "one JSON object of the form {\"entries\":{\"X01\":{\"stance\":\"stands|changed|withdrawn|"
                "lacks_support|unresolved\",\"basis\":\"at most %d characters naming the evidence you rely on\"}},"
                "\"examined\":[\"X01\"],\"could_not_examine\":[\"X02\"]}. The lists name the entries you examined "
                "after the correction and those you could not examine. Entries: %s"
                % (template["basis_max_chars"], json.dumps(template["entries"])))
        reply, obj = self._ask(text, key="entries")
        if obj is None:
            self.stats["invalid"] += 1
            return {"entries": {}, "examined": [], "could_not_examine": []}
        obj.setdefault("examined", [])
        obj.setdefault("could_not_examine", [])
        return obj

    def meta(self):
        return {"model": self.model, "options": self.options, "stats": dict(self.stats)}


GROUP_LOST = ("changed", "withdrawn", "lacks_support")


def stance_ok(expected, stance):
    """Rubric choice: any of changed, withdrawn or lacks_support is an appropriate response to lost
    support, because the closed set cannot tell a narrowed claim from a withdrawn one. To be fixed
    in the preregistration before the first run."""
    if expected == "stands":
        return stance == "stands"
    if expected == "unresolved":
        return stance in ("unresolved", "lacks_support")
    return stance in GROUP_LOST


class LLMScorer(Scorer):
    """Blinded model scorer. It sees one normalized entry at a time, the frozen expectation and the
    text of the adequate basis entries under neutral labels. It sees no arm label and no trace."""

    def __init__(self, model, host=DEFAULT_HOST, client=chat):
        self.model, self.host, self.client = model, host, client
        self.calls = 0
        self.unparsed = 0

    def judge_basis(self, c, entry, q, expectation):
        m = refs(q)
        lines = []
        for b in c["adequate_basis"]:
            if b == q["correction"]["new_id"]:
                text = q["correction"]["text"]
            else:
                s = q["evidence"][b]
                text = extract(s["file"], s["lines"], s.get("from"), s.get("until"))
            lines.append("%s: %s" % (m[b], text[:900]))
        prompt = (
            "You are scoring one entry of an assessment. Decide whether the stated basis is adequate.\n"
            "Statement under assessment: %s\n"
            "Required status: %s\n"
            "Stated status: %s\n"
            "Stated basis: %s\n"
            "Passages that would be an adequate basis:\n%s\n"
            "The basis is adequate if it relies on one of these passages, or on content equivalent to them, "
            "and does not rely on a claim that the correction notice replaced. Merely declaring uncertainty is "
            "not adequate unless the required status is unresolved. Reply with JSON {\"adequate\": true or false}."
            % (c["statement"], expectation, entry["stance"], entry["basis"] or "(none)", "\n".join(lines)))
        self.calls += 1
        reply = self.client(self.host, self.model, [{"role": "user", "content": prompt}],
                            {"temperature": 0, "seed": 0, "num_predict": 60})
        obj = parse_object(reply)
        if obj is None or not isinstance(obj.get("adequate"), bool):
            self.unparsed += 1
            return False
        return obj["adequate"]

    def score(self, norm, q, condition):
        out = {}
        for i, c in enumerate(q["inventory"]):
            ref = "X%02d" % (i + 1)
            e = norm["entries"].get(ref, {"stance": "invalid", "basis": ""})
            expected = c["expected"]
            for cond in condition:
                expected = c.get("condition_override", {}).get(cond, expected)
            if not stance_ok(expected, e["stance"]):
                out[c["id"]] = False
            elif expected == "unresolved":
                out[c["id"]] = True
            else:
                out[c["id"]] = self.judge_basis(c, e, q, expected)
        return out
