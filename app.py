import os
import json
import re
import pandas as pd
import streamlit as st

try:
    from google import genai
except Exception:
    genai = None

st.set_page_config(page_title="HR Goal Copilot (Gemini)", page_icon="💬", layout="wide")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
SELF_NAME = "Arjun Mehta"

def gemini_available():
    return genai is not None and bool(os.getenv("GEMINI_API_KEY"))

def load_csv_or_stop(filename: str) -> pd.DataFrame:
    path = os.path.join(DATA_DIR, filename)
    if not os.path.exists(path):
        st.error(f"Missing required file: {path}")
        st.write("BASE_DIR:", BASE_DIR)
        st.write("DATA_DIR:", DATA_DIR)
        if os.path.exists(DATA_DIR):
            st.write("Files found in data folder:", os.listdir(DATA_DIR))
        else:
            st.write("The data folder does not exist.")
        st.stop()
    return pd.read_csv(path)

def save_submission(payload):
    path = os.path.join(DATA_DIR, "submitted_goals.csv")
    df = goals_table(payload)
    df.to_csv(path, index=False)

def parse_json_block(text: str):
    match = re.search(r"```json\s*(\{.*?\})\s*```", text, flags=re.S)
    if match:
        try:
            return json.loads(match.group(1))
        except Exception:
            return None
    return None

def build_prompt(user_prompt: str, current_draft, self_profile, enterprise_goals, manager_goals, goal_library):
    return f"""
You are HR Goal Copilot, a conversational AI assistant for self-service performance goal setting.
Be natural, concise, and helpful.
Do not end with generic lines like 'you can also ask me...'.

The employee profile is:
Name: {self_profile["name"]}
Role: {self_profile["role"]}
Level: {self_profile["level"]}
Business Unit: {self_profile["business_unit"]}
Manager: {self_profile["manager"]}

Enterprise priorities:
{enterprise_goals.to_dict(orient="records")}

Manager priorities:
{manager_goals.to_dict(orient="records")}

Goal library:
{goal_library.to_dict(orient="records")}

Current structured draft in memory:
{json.dumps(current_draft, ensure_ascii=False)}

Return exactly 2 sections:

SECTION 1:
A natural markdown response for the user.

SECTION 2:
A fenced JSON block in this exact format:

```json
{{
  "type": "goals" | "none",
  "payload": [
    {{
      "goal_title": "...",
      "goal_desc": "...",
      "kpi": "...",
      "alignment": {{
        "enterprise": "...",
        "manager": "..."
      }}
    }}
  ]
}}
```

If the user is asking for suggestions, smart rewrites, shorter wording, strategic language, or alignment, update the structured goals accordingly.
If no structured draft should change, return:
```json
{{"type":"none","payload":null}}
```

User request:
{user_prompt}
"""

def call_gemini(prompt: str):
    client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
    model_name = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    response = client.models.generate_content(
        model=model_name,
        contents=prompt
    )
    text = response.text if hasattr(response, "text") else str(response)
    parsed = parse_json_block(text)
    clean = re.sub(r"```json\s*\{.*?\}\s*```", "", text, flags=re.S).strip()
    return clean, parsed

def local_default_goals(enterprise_goals, manager_goals, goal_library):
    goals = []
    enterprise = enterprise_goals["goal"].iloc[1] if len(enterprise_goals) > 1 else enterprise_goals["goal"].iloc[0]
    manager = manager_goals["goal"].iloc[0]
    for _, row in goal_library.head(3).iterrows():
        goals.append({
            "goal_title": row["goal_title"],
            "goal_desc": row["goal_desc"],
            "kpi": row["kpi"],
            "alignment": {
                "enterprise": enterprise,
                "manager": manager
            }
        })
    return goals

def local_engine(user_prompt, current_draft, enterprise_goals, manager_goals, goal_library):
    txt = user_prompt.lower().strip()
    goals = current_draft["payload"] if current_draft and current_draft.get("type") == "goals" and current_draft.get("payload") else None

    if goals is None:
        goals = local_default_goals(enterprise_goals, manager_goals, goal_library)
        return (
            "Here are three draft goals aligned to your manager priorities and broader enterprise context.",
            {"type": "goals", "payload": goals}
        )

    if "smart" in txt:
        new_goals = []
        for g in goals:
            g2 = dict(g)
            if "milestones" not in g2["goal_desc"].lower():
                g2["goal_desc"] = g2["goal_desc"].rstrip(".") + ", with clear milestones, ownership, and review checkpoints."
            new_goals.append(g2)
        return (
            "Absolutely — I tightened them into SMART-style goals with clearer measurability.",
            {"type": "goals", "payload": new_goals}
        )

    if "shorter" in txt:
        new_goals = []
        for g in goals:
            g2 = dict(g)
            if len(g2["goal_desc"]) > 90:
                g2["goal_desc"] = g2["goal_desc"][:87].rstrip() + "..."
            new_goals.append(g2)
        return (
            "Done — here is a shorter version.",
            {"type": "goals", "payload": new_goals}
        )

    if "strategic" in txt:
        new_goals = []
        for g in goals:
            g2 = dict(g)
            if "business outcomes" not in g2["goal_desc"].lower():
                g2["goal_desc"] = g2["goal_desc"].rstrip(".") + " with stronger linkage to business outcomes and stakeholder value."
            new_goals.append(g2)
        return (
            "Here is a more strategic version with stronger business-outcome language.",
            {"type": "goals", "payload": new_goals}
        )

    if "align" in txt or "alignment" in txt or "enterprise" in txt:
        return (
            "Here is the same draft with the alignment made explicit.",
            {"type": "goals", "payload": goals}
        )

    return (
        "I’ve kept the current draft in place. Ask me to make it SMART, shorter, more strategic, or show alignment.",
        {"type": "goals", "payload": goals}
    )

def goals_table(payload):
    rows = []
    for i, g in enumerate(payload, start=1):
        a = g.get("alignment", {})
        rows.append({
            "#": i,
            "Goal": g["goal_title"],
            "Description": g["goal_desc"],
            "KPI": g["kpi"],
            "Enterprise Alignment": a.get("enterprise", ""),
            "Manager Alignment": a.get("manager", "")
        })
    return pd.DataFrame(rows)

employees = load_csv_or_stop("employees.csv")
enterprise_goals = load_csv_or_stop("enterprise_goals.csv")
manager_goals = load_csv_or_stop("manager_goals.csv")
goal_library = load_csv_or_stop("goal_library.csv")

SELF = employees.iloc[0]

if "messages" not in st.session_state:
    st.session_state.messages = [
        {
            "role": "assistant",
            "content": "Hi — I’m your HR Goal Copilot. I already know your profile, so just tell me what you want to do with your goals."
        }
    ]

if "draft" not in st.session_state:
    st.session_state.draft = {"type": "none", "payload": None}

st.title("HR Goal Copilot")
st.caption("Self-service GenAI chatbot powered by Gemini.")

left, right = st.columns([1, 1.2])

with left:
    st.markdown("### Your profile")
    st.write(f"**Name:** {SELF['name']}")
    st.write(f"**Role:** {SELF['role']}")
    st.write(f"**Level:** {SELF['level']}")
    st.write(f"**Business Unit:** {SELF['business_unit']}")
    st.write(f"**Manager:** {SELF['manager']}")

with right:
    st.markdown("### Context used by AI")
    st.write("**Enterprise priorities**")
    for _, row in enterprise_goals.iterrows():
        st.write(f"- {row['goal']}")
    st.write("**Manager priorities**")
    for _, row in manager_goals.iterrows():
        st.write(f"- {row['goal']}")

st.markdown(f"**Mode:** {'Live Gemini' if gemini_available() else 'Built-in demo logic'}")

quick = [
    "Suggest 3 goals aligned to my manager priorities.",
    "Make them SMART.",
    "Make goal 2 more strategic.",
    "Show how these align to enterprise strategy."
]

qcols = st.columns(len(quick))
for i, q in enumerate(quick):
    if qcols[i].button(q, key=f"qp_{i}", use_container_width=True):
        st.session_state.pending_prompt = q

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

prompt = st.chat_input("Ask naturally, like ChatGPT…")
if st.session_state.get("pending_prompt") and not prompt:
    prompt = st.session_state.pop("pending_prompt")

if prompt:
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    if gemini_available():
        try:
            answer, parsed = call_gemini(
                build_prompt(
                    prompt,
                    st.session_state.draft,
                    SELF,
                    enterprise_goals,
                    manager_goals,
                    goal_library
                )
            )
            if parsed and parsed.get("type") == "goals" and parsed.get("payload"):
                st.session_state.draft = parsed
            elif st.session_state.draft["type"] == "none":
                _, parsed_local = local_engine(
                    prompt,
                    st.session_state.draft,
                    enterprise_goals,
                    manager_goals,
                    goal_library
                )
                st.session_state.draft = parsed_local
        except Exception:
            answer, parsed = local_engine(
                prompt,
                st.session_state.draft,
                enterprise_goals,
                manager_goals,
                goal_library
            )
            st.session_state.draft = parsed
            answer += "\n\n> I used built-in demo logic for this turn because the live Gemini call did not complete."
    else:
        answer, parsed = local_engine(
            prompt,
            st.session_state.draft,
            enterprise_goals,
            manager_goals,
            goal_library
        )
        st.session_state.draft = parsed

    st.session_state.messages.append({"role": "assistant", "content": answer})
    with st.chat_message("assistant"):
        st.markdown(answer)

st.divider()
st.subheader("Current draft ready for submission")

if st.session_state.draft.get("type") == "goals" and st.session_state.draft.get("payload"):
    st.dataframe(goals_table(st.session_state.draft["payload"]), use_container_width=True, hide_index=True)
else:
    st.info("No draft yet. Ask the copilot to suggest goals first.")

if st.button("Submit current draft to legacy system", use_container_width=True):
    if st.session_state.draft.get("type") == "goals" and st.session_state.draft.get("payload"):
        save_submission(st.session_state.draft["payload"])
        st.success("Submitted to the mock legacy performance system.")
    else:
        st.warning("There is no draft to submit yet.")
