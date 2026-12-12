import joblib  # loads the saved model

model = joblib.load("triage_model.joblib")  # the classifier we trained

teams = {  # which team handles each category
    "outage": "Network Operations",
    "technical": "Tech Support",
    "billing": "Billing Team",
    "account": "Account Services",
}

replies = {  # first-reply drafts for each category
    "outage": "Hi, thanks for letting us know. We're aware of a possible outage in your area and our network team is working on it now. We'll update you as soon as service is back.",
    "technical": "Hi, sorry your service isn't working properly. Please try restarting your router by unplugging it for 30 seconds. If that doesn't fix it, our tech team will be in touch shortly.",
    "billing": "Hi, thanks for reaching out about your bill. Our billing team is reviewing your account and will get back to you within one business day.",
    "account": "Hi, thanks for getting in touch. Our account team will help you with this shortly. For password resets, you can also use the 'Forgot password' link on the sign-in page.",
}

generic_reply = "Hi, thanks for reaching out. A member of our team will review your message and get back to you shortly."  # for unsure tickets

def triage(ticket):  # the agent: read a ticket, decide, and act
    probs = model.predict_proba([ticket])[0]  # how sure it is about each category
    best = probs.argmax()  # position of the most likely category
    category = model.classes_[best]  # the category name
    confidence = round(float(probs[best]), 2)  # how sure, from 0 to 1
    urgency = "URGENT" if category == "outage" else "normal"  # outages jump the queue

    if confidence < 0.6:  # not sure? hand it to a human instead of guessing
        team = "Human review"
        reply = generic_reply  # safe, general reply
    else:
        team = teams[category]
        reply = replies[category]  # reply that fits the category

    return {
        "category": category,
        "confidence": confidence,
        "urgency": urgency,
        "route_to": team,
        "draft_reply": reply,
    }

if __name__ == "__main__":  # only runs when you start this file directly
    tests = [
        "no internet on my whole street since 8am",
        "u charged me twice!!",
        "how do i change my password",
        "hello",
    ]
    for ticket in tests:
        print("TICKET:", ticket)
        print(triage(ticket))
        print()