import csv
import io
import json
import os
import time

import streamlit as st
from google import genai
from google.genai import types

st.set_page_config(page_title="Order Cleaner", page_icon="🧁", layout="centered")

try:
    for secret_name in ("GEMINI_API_KEY", "ACCESS_CODE"):
        if secret_name in st.secrets:
            os.environ[secret_name] = st.secrets[secret_name]
except Exception:
    pass

MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-2.5-flash-lite",
    "gemini-2.5-flash",
]
FIELDS = ["customer", "item", "quantity", "pickup_day", "phone"]
MAX_MESSAGES = 30

SAMPLE = "\n".join([
    "hi this is ravi, need 2 choc cakes for friday pls. my no 555-0142",
    "Priya here - 1 dozen cupcakes saturday morning, call 555-0178",
    "need bread x3 tomorrow",
    "Meera: 4 croissants and 2 muffins friday",
    "one vanilla cake pickup sunday?? ur closed lol so saturday. John 555-0156",
    "3 doughnuts friday... name Zoya, no phone, just msg me here",
])

INSTRUCTIONS = (
    "You clean up customer orders for a bakery. "
    "Read the messy message and return ONLY a JSON object with these keys: "
    "customer, phone, pickup_day, items. "
    "items is a list, and each entry has the keys item and quantity. "
    "If the message orders several different things, make one entry for each. "
    "quantity must be a number (a dozen means 12). "
    "Write pickup_day with a capital first letter, like Friday. "
    "If the customer changed their mind, use the final choice. "
    "If something is not in the message, use null. "
    "Never guess. Fix obvious spelling, but do not invent details.\n\n"
    "MESSAGE: "
)

st.markdown(
    """
<style>
#MainMenu, footer, header {visibility: hidden;}
.block-container {padding-top: 1.6rem; max-width: 820px;}
.hero {
    background: linear-gradient(135deg, #ff9a5a, #e8556d);
    border-radius: 20px; padding: 28px 30px; margin-bottom: 18px;
}
.hero h1 {margin: 0 0 6px 0; font-size: 2.1rem; color: #ffffff; padding: 0;}
.hero p {margin: 0; font-size: 1.05rem; color: #ffffff; opacity: 0.95;}
.step {
    border: 1px solid rgba(128, 128, 128, 0.3);
    border-radius: 14px; padding: 14px 16px; min-height: 92px;
}
.step b {display: block; margin-bottom: 3px;}
.step span {opacity: 0.75; font-size: 0.9rem;}
.note {opacity: 0.65; font-size: 0.82rem; margin-top: 28px;}
button[kind="primary"] {
    background: linear-gradient(135deg, #ff9a5a, #e8556d);
    border: none; color: #ffffff; font-weight: 600; border-radius: 12px;
}
button[kind="primary"]:hover {filter: brightness(1.08); color: #ffffff;}
</style>
""",
    unsafe_allow_html=True,
)


@st.cache_resource
def get_client():
    return genai.Client(http_options=types.HttpOptions(timeout=30000))


def ask_ai(prompt):
    client = get_client()
    last_error = ""
    for model in MODELS:
        try:
            response = client.models.generate_content(
                model=model,
                contents=prompt,
                config=types.GenerateContentConfig(response_mime_type="application/json"),
            )
            return response.text
        except Exception as error:
            last_error = str(error)[:120]
            time.sleep(1)
    raise RuntimeError(last_error)


def clean_messages(lines, progress):
    rows = []
    for number, line in enumerate(lines, start=1):
        try:
            data = json.loads(ask_ai(INSTRUCTIONS + line))
            items = data.get("items") or [{"item": None, "quantity": None}]
            for entry in items:
                rows.append({
                    "customer": data.get("customer"),
                    "item": entry.get("item"),
                    "quantity": entry.get("quantity"),
                    "pickup_day": data.get("pickup_day"),
                    "phone": data.get("phone"),
                    "needs_review": "",
                    "original": line,
                })
        except Exception:
            row = {key: None for key in FIELDS}
            row["needs_review"] = "YES"
            row["original"] = line
            rows.append(row)
        progress.progress(
            number / len(lines),
            text="Cleaning message " + str(number) + " of " + str(len(lines)) + "...",
        )
        time.sleep(1)
    return rows


def make_csv(rows):
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=FIELDS + ["needs_review", "original"])
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8-sig")


def load_sample():
    st.session_state["messages"] = SAMPLE


def load_file():
    uploaded = st.session_state.get("upload")
    if uploaded is not None:
        st.session_state["messages"] = uploaded.getvalue().decode("utf-8", errors="ignore")


def clear_all():
    st.session_state["messages"] = ""
    st.session_state.pop("rows", None)
    st.session_state.pop("count", None)


st.session_state.setdefault("messages", "")

st.markdown(
    """
<div class="hero">
    <h1>🧁 Order Cleaner</h1>
    <p>Turn messy customer messages into a clean order sheet in one click.</p>
</div>
""",
    unsafe_allow_html=True,
)

step1, step2, step3 = st.columns(3)
step1.markdown('<div class="step"><b>1. Paste</b><span>Add your customer messages, one order per line.</span></div>', unsafe_allow_html=True)
step2.markdown('<div class="step"><b>2. Clean</b><span>The AI reads each message and fills in the table.</span></div>', unsafe_allow_html=True)
step3.markdown('<div class="step"><b>3. Download</b><span>Check the result and save it as a spreadsheet.</span></div>', unsafe_allow_html=True)

st.write("")

if not os.environ.get("GEMINI_API_KEY"):
    st.error("The AI key is missing. Set GEMINI_API_KEY in the window that runs this page, then restart it.")
    st.stop()

access_code = os.environ.get("ACCESS_CODE")
if access_code and st.text_input("🔒 Access code", type="password") != access_code:
    st.info("Enter the access code to use this tool.")
    st.stop()

st.button("✨ Try with sample orders", on_click=load_sample)

with st.expander("Or upload a .txt file (for example an exported chat)"):
    st.file_uploader("Choose a .txt file", type=["txt"], key="upload", on_change=load_file)

st.text_area(
    "Customer messages (one per line)",
    key="messages",
    height=230,
    placeholder="hi this is ravi, need 2 choc cakes for friday pls. my no 555-0142",
)

pasted_lines = [line.strip() for line in st.session_state["messages"].splitlines() if line.strip()]
if pasted_lines:
    note = str(len(pasted_lines)) + " message(s) found."
    if len(pasted_lines) > MAX_MESSAGES:
        note += " Only the first " + str(MAX_MESSAGES) + " will be cleaned."
    st.caption(note)

clean_col, clear_col = st.columns([3, 1])
clean_clicked = clean_col.button("Clean my orders", type="primary", use_container_width=True)
clear_col.button("Clear", on_click=clear_all, use_container_width=True)

if clean_clicked:
    if not pasted_lines:
        st.warning("Please paste at least one message first.")
    else:
        lines = pasted_lines[:MAX_MESSAGES]
        progress = st.progress(0.0, text="Starting...")
        st.session_state["rows"] = clean_messages(lines, progress)
        st.session_state["count"] = len(lines)
        progress.empty()

rows = st.session_state.get("rows")
if rows:
    review = sum(1 for row in rows if row["needs_review"])
    st.write("")
    m1, m2, m3 = st.columns(3)
    m1.metric("Messages read", st.session_state.get("count", 0))
    m2.metric("Order rows", len(rows))
    m3.metric("Need a check", review)

    table = []
    for row in rows:
        table.append({
            "Customer": row["customer"],
            "Item": row["item"],
            "Qty": row["quantity"],
            "Pickup day": row["pickup_day"],
            "Phone": row["phone"],
            "Check": "⚠️ Check" if row["needs_review"] else "",
            "Original message": row["original"],
        })
    st.dataframe(table, use_container_width=True, hide_index=True)

    if review:
        st.warning("Some messages could not be read. Fill those rows in by hand.")

    st.download_button(
        "⬇️ Download as spreadsheet (CSV)",
        data=make_csv(rows),
        file_name="clean_orders.csv",
        mime="text/csv",
        type="primary",
        use_container_width=True,
    )
    st.caption("Always compare with the original message. The AI can make mistakes.")

st.markdown(
    '<div class="note">Messages are sent to Google\'s AI to be read. Only use this with orders you are allowed to share.</div>',
    unsafe_allow_html=True,
)