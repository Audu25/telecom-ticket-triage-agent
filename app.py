import streamlit as st  # turns Python into a web page
from agent import triage  # brings in our agent from agent.py

st.set_page_config(page_title="Telecom Ticket Triage Agent", page_icon="📡")  # browser tab title and icon
st.title("Telecom Ticket Triage Agent")  # big heading
st.write(
    "Paste a customer support ticket. The agent sorts it, flags outages as urgent, "
    "routes it to the right team, and drafts a first reply."
)  # short intro for visitors

examples = [  # ready-made tickets so recruiters can click and try
    "no internet on my whole street since 8am",
    "u charged me twice!!",
    "wifi keeps dropping every few mins",
    "how do i change my password",
    "hello",
]
choice = st.selectbox("Try an example, or write your own below", [""] + examples)  # dropdown
ticket = st.text_area("Customer ticket", value=choice, height=120)  # box to type a ticket

if st.button("Triage ticket", type="primary") and ticket.strip():  # when the button is clicked
    result = triage(ticket)  # run the agent

    col1, col2, col3 = st.columns(3)  # three boxes side by side
    col1.metric("Category", result["category"])
    col2.metric("Urgency", result["urgency"])
    col3.metric("Confidence", f'{result["confidence"]:.0%}')  # shows 0.89 as 89%

    if result["urgency"] == "URGENT":  # red banner for outages
        st.error("Outage detected: moved to the front of the queue.")
    if result["route_to"] == "Human review":  # yellow banner when unsure
        st.warning("The agent isn't sure, so a person will review this ticket.")

    st.write("**Route to:**", result["route_to"])  # which team gets it
    st.text_area("Draft reply (a support agent checks it before sending)", result["draft_reply"], height=120)

st.caption("Built on synthetic tickets. No real customer data is used.")  # honest note at the bottom