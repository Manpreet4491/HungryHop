"""hop-support-app (HungryHop, R15).

Flask chat UI for the HungryHop support copilot. Each question is forwarded to the
`support-copilot` model serving endpoint (R14), which serves
hop.genai.support_copilot@champion - the R12 tool-calling agent behind the R13 input
guardrail. Auth is the app's service principal (WorkspaceClient ambient credentials)
with CAN_QUERY on the endpoint. Compensation amounts come only from the deterministic
decide_compensation function inside the served model.
"""
import os
from flask import Flask, jsonify, render_template_string, request
from databricks.sdk import WorkspaceClient

app = Flask(__name__)
w = WorkspaceClient()
SERVING_ENDPOINT = os.getenv("SERVING_ENDPOINT", "support-copilot")

PAGE = """<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>HungryHop - Support Copilot</title>
  <style>
    body { font-family: -apple-system, "Segoe UI", Roboto, sans-serif; max-width: 720px;
           margin: 40px auto; background: #fffdf5; color: #26221c; }
    h1 { color: #ff6b35; font-size: 22px; }
    #chat { border: 1px solid #f0d9c0; border-radius: 10px; height: 420px;
            overflow-y: auto; padding: 16px; background: #fff; }
    .msg { margin: 8px 0; padding: 10px 14px; border-radius: 12px; max-width: 85%; line-height: 1.4; }
    .user { background: #ffe8d2; margin-left: auto; text-align: right; }
    .bot { background: #eef5ee; }
    form { display: flex; gap: 8px; margin-top: 12px; }
    input { flex: 1; padding: 10px; border: 1px solid #d9b890; border-radius: 6px; font-size: 15px; }
    button { padding: 10px 18px; background: #ff6b35; color: #fff; border: 0;
             border-radius: 6px; font-size: 15px; cursor: pointer; }
    button:disabled { background: #d9b890; }
    .err { color: #a33; }
  </style>
</head>
<body>
  <h1>HungryHop &mdash; Support Copilot (hop-support-app)</h1>
  <div id="chat"></div>
  <form id="f" autocomplete="off">
    <input id="q" placeholder="Ask about an order, ticket, or delivery SOP..." autofocus>
    <button id="b" type="submit">Send</button>
  </form>
  <script>
    const chat = document.getElementById('chat');
    function add(text, who) {
      const d = document.createElement('div');
      d.className = 'msg ' + who; d.textContent = text; chat.appendChild(d);
      chat.scrollTop = chat.scrollHeight;
    }
    add('Welcome! Ask me about orders, late deliveries, coupons, refunds, or the SOPs.', 'bot');
    document.getElementById('f').addEventListener('submit', async (e) => {
      e.preventDefault();
      const inp = document.getElementById('q'), btn = document.getElementById('b');
      const q = inp.value.trim(); if (!q) return;
      add(q, 'user'); inp.value = ''; btn.disabled = true;
      try {
        const r = await fetch('/api/chat', {method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({question: q})});
        const j = await r.json();
        add(j.answer || j.error || JSON.stringify(j), 'bot');
      } catch (err) { add('Request failed: ' + err, 'bot err'); }
      btn.disabled = false; inp.focus();
    });
  </script>
</body>
</html>"""


@app.route("/")
def index():
    return render_template_string(PAGE)


@app.route("/api/chat", methods=["POST"])
def chat():
    """One chat turn -> one serving-endpoint invocation (support-copilot, champion)."""
    data = request.get_json(silent=True) or {}
    question = (data.get("question") or "").strip()
    if not question:
        return jsonify({"error": "empty question"}), 400
    try:
        # Use the SDK's query() - it builds the correct invocations URL for
        # whatever SDK version the Apps runtime installed (a hand-built
        # api_client.do path 404s with "No API found for ...").
        resp = w.serving_endpoints.query(
            name=SERVING_ENDPOINT,
            dataframe_records=[{"question": question}],
        )
    except Exception as exc:  # surface serving errors to the UI
        return jsonify({"error": f"endpoint call failed: {str(exc)[:300]}"}), 502
    preds = (resp.as_dict().get("predictions") if resp is not None else None) or []
    answer = preds[0].get("answer", str(resp)) if preds else str(resp)
    return jsonify({"answer": answer, "endpoint": SERVING_ENDPOINT})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "8000")))