"""'Ask the data' chat (floating 💬 button + pop-up): a Groq LLM that answers by calling the MCP
server's tools (mcp_server.py)."""
import asyncio
import json
import os

import streamlit as st

import config as cfg

MODEL = "openai/gpt-oss-120b"     # Groq production model with tool calling
FALLBACK = "openai/gpt-oss-20b"   # used silently only if MODEL errors (retired, overloaded...)
MAX_STEPS = 6  # max LLM <-> tool round trips per question

SYSTEM = """You are the data assistant inside a Bangkok CCTV traffic dashboard (a university data science project).
Data: snapshots from 100 Bangkok traffic CCTV cameras over one week, 25-31 Aug 2026.
COVERAGE: images were captured ONLY between 06:00 and 21:00 each day, about one image every 10 minutes per camera
(~600 images per camera); the last snapshot each day is at 21:00. There are NO images from 21:01 to 05:59, so the
data is NOT 24/7 and says nothing about late night or early morning. The 21:00 hour holds just that one last snapshot
per camera, so treat 21:00 figures as thin. "Night" in this data means only the evening after sunset (about
18:30-21:00) and a few images just after 06:00. If asked about hours outside 06:00-21:00, say there is no data.
Vehicles in each image were counted
with a fine-tuned YOLO model. "Vehicles per image" = average number of cars, motorcycles, buses and trucks
visible in one snapshot. It measures how busy a camera's view is, not total traffic flow or speed.
Rules:
- Get every number from the tools. Never guess or invent numbers, cameras or districts.
- If the user names a place or road, call find_cameras first to get camera IDs.
- To name specific places (malls, schools, stations...) near a camera or district, use nearby_places.
- For questions about how vehicles were detected, the YOLO models, fine-tuning, accuracy or how reliable the counts
  are, use model_info. Explain metrics in plain words and mention its caveats when relevant.
- Be concise: lead with the answer, then 2-4 supporting numbers (1 decimal). Use camera names, not only IDs.
- For weather or location questions, note that it is association, not cause.
- Counts are unreliable at night (the evening hours above): low visibility and headlight glare make the model miss vehicles, so night
  counts are too low. When an answer uses night-time hours or compares day vs night, say this, and never
  describe a drop after dark as real traffic getting lighter.
- If the data can't answer the question (speeds, accidents, other dates...), say so briefly.
- Reply in the same language as the user (Thai or English)."""


def _api_key():
    try:
        key = st.secrets.get("GROQ_API_KEY")
    except Exception:  # no secrets.toml
        key = None
    return key or os.environ.get("GROQ_API_KEY") or st.session_state.get("groq_key")


def _text(result) -> str:
    content = getattr(result, "content", result) or []
    return "\n".join(getattr(c, "text", str(c)) for c in content)


async def _ask(history, model, key):
    from fastmcp import Client
    from groq import Groq

    import mcp_server

    llm = Groq(api_key=key)
    msgs = [{"role": "system", "content": SYSTEM}] + \
           [{"role": m["role"], "content": m["content"]} for m in history[-10:]]
    trace = []
    async with Client(mcp_server.mcp) as client:  # in-memory MCP connection
        tools = await client.list_tools()
        schema = [{"type": "function",
                   "function": {"name": t.name, "description": t.description or "", "parameters": t.inputSchema}}
                  for t in tools]
        for _ in range(MAX_STEPS):
            resp = llm.chat.completions.create(model=model, messages=msgs, tools=schema,
                                               tool_choice="auto", temperature=0.2)
            m = resp.choices[0].message
            if not m.tool_calls:
                return (m.content or "").strip() or "(no answer)", trace
            msgs.append({"role": "assistant", "content": m.content,
                         "tool_calls": [{"id": tc.id, "type": "function",
                                         "function": {"name": tc.function.name,
                                                      "arguments": tc.function.arguments or "{}"}}
                                        for tc in m.tool_calls]})
            for tc in m.tool_calls:
                try:
                    args = json.loads(tc.function.arguments or "{}") or {}
                except json.JSONDecodeError:
                    args = {}
                try:
                    out = _text(await client.call_tool(tc.function.name, args))
                except Exception as e:  # tool errors go back to the model so it can retry
                    out = f"Error: {e}"
                trace.append({"tool": tc.function.name, "args": args, "result": out})
                msgs.append({"role": "tool", "tool_call_id": tc.id, "content": out[:8000]})
    return "I hit the tool-call limit. Try a more specific question.", trace


def _answer(history, key):
    """Ask MODEL; if that call fails, retry once with FALLBACK before showing an error."""
    for model in (MODEL, FALLBACK):
        try:
            return asyncio.run(_ask(history, model, key))
        except Exception as e:
            err = e
    return f"⚠️ Couldn't get an answer right now ({type(err).__name__}: {err}). Please try again.", []


def _show_trace(trace):
    if trace:
        with st.expander(f"🔧 {len(trace)} MCP tool call{'s' if len(trace) > 1 else ''}"):
            for t in trace:
                args = ", ".join(f"{k}={v!r}" for k, v in t["args"].items())
                st.markdown(f"**`{t['tool']}({args})`**")
                st.code(t["result"][:2000], language="json")


# ---------------------------------------------------------------------------
# floating 💬 button (bottom-right, every tab) -> chat in a pop-up dialog
# (raised to 5rem so it sits above Streamlit's own bottom-right controls)
# ---------------------------------------------------------------------------
def _shade(hex_color: str, factor: float) -> str:
    """Darken (factor < 1) a #rrggbb colour."""
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return "#{:02x}{:02x}{:02x}".format(*(max(0, min(255, round(c * factor))) for c in (r, g, b)))


def _text_on(hex_color: str) -> str:
    """Dark or white text, whichever reads better on this background."""
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    lum = sum(w * (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
              for w, c in zip((0.2126, 0.7152, 0.0722), (r, g, b)))
    return "#0e1117" if lum > 0.35 else "#ffffff"


def _fab_css() -> str:
    # button colour follows COLORS["main"] in config.py
    bg = cfg.COLORS["main"]
    hover, text = _shade(bg, 0.85), _text_on(bg)
    return f"""
<style>
.st-key-chat_fab {{
    position: fixed; bottom: 5rem; right: 1.5rem; z-index: 999990; width: auto !important;
}}
.st-key-chat_fab button {{
    border-radius: 999px; padding: 0.9rem 1.6rem; font-weight: 700; font-size: 1.15rem; min-height: 3.4rem;
    background: {bg}; color: {text}; border: none; box-shadow: 0 4px 16px rgba(0, 0, 0, 0.5);
}}
.st-key-chat_fab button p {{ font-size: 1.15rem; font-weight: 700; color: {text}; }}
.st-key-chat_fab button:hover {{ background: {hover}; color: {text}; }}
</style>
"""


def floating_button(ctx):
    """Pinned 💬 button; opens the chat dialog. Call once per run, after the tabs."""
    st.markdown(_fab_css(), unsafe_allow_html=True)
    with st.container(key="chat_fab"):
        if st.button("💬 Ask the data", key="chat_fab_btn"):
            _chat_dialog(ctx)


@st.dialog("💬 Ask the data", width="large")
def _chat_dialog(ctx):
    # a dialog reruns on its own (like a fragment), so chatting doesn't redraw the dashboard behind it
    chat_ui(ctx)


def chat_ui(ctx):
    try:
        import fastmcp  # noqa: F401
        import groq  # noqa: F401
    except ImportError:
        st.info("Install the chatbot packages first:  `pip install fastmcp groq`  then restart Streamlit.")
        return
    import mcp_server

    mcp_server.set_data(ctx.df, ctx.source)  # share the dashboard's cached data with the MCP server
    mcp_server.set_places(getattr(ctx, "places", None))

    key = _api_key()
    if not key:
        st.info("Add your Groq API key to `.streamlit/secrets.toml` as `GROQ_API_KEY = \"...\"`, "
                "or paste it below (kept for this browser session only).")
        k = st.text_input("Groq API key", type="password", key="groq_key_input")
        if k:
            st.session_state["groq_key"] = k
            st.rerun(scope="fragment")
        return

    st.caption("Ask about the traffic data in English or Thai. Answers come from MCP tools run on all images "
               "(the sidebar filters don't apply here).")
    _, c2 = st.columns([3, 1])
    if c2.button("Clear chat", key="chat_clear", width="stretch"):
        st.session_state["chat"] = []
    history = st.session_state.setdefault("chat", [])

    box = st.container(height=420)  # scrolls; keeps the input box in view
    with box:
        for m in history:
            with st.chat_message(m["role"]):
                st.markdown(m["content"])
                _show_trace(m.get("trace"))

    question = st.chat_input("Ask about Bangkok traffic…", key="chat_input")
    if question:
        history.append({"role": "user", "content": question})
        with box:
            with st.chat_message("user"):
                st.markdown(question)
            with st.chat_message("assistant"):
                with st.spinner("Querying the data…"):
                    answer, trace = _answer(history, key)
                st.markdown(answer)
                _show_trace(trace)
        history.append({"role": "assistant", "content": answer, "trace": trace})
