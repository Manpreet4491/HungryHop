"""HungryHop support copilot — MLflow pyfunc model (R14).

Wraps the R12 tool-calling agent (four UC functions in hop.genai, executed on the SQL
warehouse via statement_execution) behind the R13 input guardrail. Every LLM call runs at
temperature 0 on databricks-meta-llama-3-3-70b-instruct. Compensation amounts come only
from the deterministic decide_compensation function.
"""

import importlib.util
import json
import os
import re

import mlflow
from databricks.sdk import WorkspaceClient
from mlflow.deployments import get_deploy_client

SYSTEM_PROMPT = """You are the HungryHop support copilot for customer-support agents.

You answer questions about orders, tickets and delivery SOPs. You MUST ground every factual statement in tool output; never invent data. Call each tool AT MOST ONCE with the same arguments.

Routing rules:
1. For any question about a specific order's stored facts (status, times, class, tier, ticket issue code), call lookup_order with the order id. These are the only order facts; never guess them.
2. To decide compensation for a late or cancelled order, first read the order with lookup_order, then call decide_compensation exactly once with the facts you read (issue code from the ticket, status, delivery class, minutes past promise, tier, order value). decide_compensation is the deterministic decider; never invent coupon or refund amounts.
3. For questions about what the SOP says in general (lateness thresholds, coupon amounts, tier multipliers, refunds, masking), call search_sop. Cite the chunk_id(s) you actually used in square brackets at the end of your answer. Never cite a chunk you did not read.
4. Answer in 2-4 sentences. If neither the tools nor the SOP chunks contain the answer, say so plainly instead of guessing.
"""

TOOLS = [
    {"type": "function", "function": {"name": "lookup_order", "description": "Stored facts for ONE order (status, class, times, minutes past promise, order value, customer tier, most recent ticket issue code).", "parameters": {"type": "object", "properties": {"order_id": {"type": "string", "description": "e.g. ORD-50003"}}, "required": ["order_id"]}}},
    {"type": "function", "function": {"name": "search_sop", "description": "Hybrid search over the HungryHop SOP binder. ONLY for SOP rules (thresholds, coupons, tiers, refunds), never for a specific order's data.", "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}},
    {"type": "function", "function": {"name": "decide_compensation", "description": "Deterministic compensation decider per the SOP binder. Pass the facts read from lookup_order.", "parameters": {"type": "object", "properties": {"issue_code": {"type": "string"}, "order_status": {"type": "string"}, "delivery_class": {"type": "string"}, "minutes_past_promise": {"type": "number"}, "customer_tier": {"type": "string"}, "order_value": {"type": "number"}}, "required": ["issue_code", "order_status", "delivery_class", "minutes_past_promise", "customer_tier", "order_value"]}}},
]

WAREHOUSE_ID = "d69ebee515cdbada"


def _lit(v):
    return "NULL" if v is None else repr(v)


def _sql_scalar(w, sql):
    r = w.statement_execution.execute_statement(warehouse_id=WAREHOUSE_ID, statement=sql, wait_timeout="50s")
    state = r.status.state
    state_ok = (state == "SUCCEEDED") or (getattr(state, "value", state) == "SUCCEEDED")
    if not state_ok:
        msg = r.status.error.message if r.status.error else str(state)
        return {"error": str(msg)[:200]}
    rows = r.result.data_array
    if not rows:
        return []
    out = []
    for arr in rows:
        out.append({c.name: arr[i] for i, c in enumerate(r.manifest.schema.columns)})
    return out


def _execute_tool(w, name, args):
    args = args or {}
    if name == "lookup_order":
        oid = args.get("order_id", "")
        if not re.fullmatch(r"ORD-\d+", oid):
            raise ValueError(f"bad order_id {oid!r}")
        return _sql_scalar(w, f"SELECT * FROM hop.genai.lookup_order({_lit(oid)})")
    if name == "search_sop":
        qq = str(args.get("query", ""))[:300]
        if not re.fullmatch(r"[A-Za-z0-9 \-_.,'?]+", qq):
            raise ValueError(f"bad query {qq!r}")
        return _sql_scalar(w, f"SELECT chunk_id, doc_name, heading, text FROM hop.genai.search_sop({_lit(qq)})")
    if name == "decide_compensation":
        p = args
        return _sql_scalar(w, """SELECT hop.genai.decide_compensation(
            %s, %s, %s, %s, %s, %s) AS j""" % (
            _lit(p.get("issue_code")), _lit(p.get("order_status")), _lit(p.get("delivery_class")),
            _lit(p.get("minutes_past_promise")), _lit(p.get("customer_tier")), _lit(p.get("order_value"))))
    if name == "answer_sop_question":
        return _sql_scalar(w, f"SELECT hop.genai.answer_sop_question({_lit(str(args.get('question',''))[:300])}) AS j")
    raise ValueError(f"unknown tool {name}")


class HopCopilotModel(mlflow.pyfunc.PythonModel):
    def load_context(self, context):
        # Clients are created LAZILY at request time: serving containers do not
        # expose ambient credentials while loading the model (the deployment
        # fails with "cannot configure default credentials" if we try), but they
        # do inject them when handling predict requests.
        self._llm = None
        self._w = None
        # import the stdlib-only guardrail from the logged artifacts (locate it robustly)
        art = context.artifacts["guardrails"] if isinstance(context.artifacts, dict) else context.artifacts
        g = None
        for root, _dirs, files in os.walk(str(art)):
            if "guardrails.py" in files:
                g = os.path.join(root, "guardrails.py")
                break
        if g is None:
            raise RuntimeError("guardrails.py not found in model artifacts")
        spec = importlib.util.spec_from_file_location("guardrails", g)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.guardrails = mod

    def _deploy(self):
        if self._llm is None:
            self._llm = get_deploy_client("databricks")
        return self._llm

    def _client(self):
        if self._w is None:
            self._w = WorkspaceClient()  # ambient serving credentials (request time)
        return self._w

    def _run_agent(self, question, max_steps=6):
        msgs = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": question}]
        tool_calls, final = [], ""
        for _ in range(max_steps):
            resp = self._deploy().predict(endpoint="databricks-meta-llama-3-3-70b-instruct",
                                    inputs={"messages": msgs, "temperature": 0, "tools": TOOLS, "tool_choice": "auto"})
            msg = resp["choices"][0]["message"]
            calls = msg.get("tool_calls")
            if not calls:
                final = msg.get("content") or ""
                break
            msgs.append(msg)
            for c in calls:
                fname = c["function"]["name"].split("__")[-1].split(".")[-1]
                fargs = json.loads(c["function"]["arguments"] or "{}")
                try:
                    result = _execute_tool(self._client(), fname, fargs)
                except Exception as e:  # noqa: BLE001
                    result = {"error": str(e)[:200]}
                tool_calls.append({"tool": fname, "arguments": fargs})
                msgs.append({"role": "tool", "tool_call_id": c["id"], "content": json.dumps(result)[:3000]})
        cited = []
        for grp in re.findall(r"\[([^\]]*\.md#[^\]]*)\]", final):
            for part in grp.split(","):
                part = part.strip()
                if re.fullmatch(r"\d{2}_[A-Za-z_]+\.md#[^\s,]+", part):
                    cited.append(part)
        return final, tool_calls, cited

    def predict(self, model, data, params=None):
        # normalize input: dict {question: [...]}, list of dicts/strings, or a pandas DataFrame
        if isinstance(data, dict) and "question" in data:
            questions = list(data["question"])
        elif isinstance(data, list):
            questions = [d["question"] if isinstance(d, dict) else str(d) for d in data]
        else:
            questions = data["question"].astype(str).tolist()
        answers, all_tools, all_cited = [], [], []
        for q in questions:
            v = self.guardrails.check_input(q)
            if v["blocked"]:
                answers.append(self.guardrails.block_message(v["category"]))
                all_tools.append([])
                all_cited.append([])
                continue
            final, tc, cited = self._run_agent(q)
            answers.append(final)
            all_tools.append([t["tool"] for t in tc])
            all_cited.append(cited)
        import pandas as pd
        return pd.DataFrame({"question": questions, "answer": answers,
                             "tools_used": [",".join(t) for t in all_tools],
                             "cited_chunk_ids": [";".join(c) for c in all_cited]})


# MLflow 3.x code-file models require this at import time
mlflow.models.set_model(HopCopilotModel())
