import random  # picks random choices so each ticket is a bit different
import pandas as pd  # spreadsheet-style tables

random.seed(42)  # same "random" tickets every run, so results are repeatable

places = ["Elm Street", "the whole building", "my area", "downtown", "my neighborhood"]
times = ["since this morning", "for 2 hours", "since last night", "all day"]

templates = {  # many ways of saying each kind of problem
    "outage": [
        "Internet is completely down in {place} {time}",
        "No service at all, my neighbors are offline too {time}",
        "Total outage in {place}, nothing works {time}",
        "Cable and internet both dead {time}, is there an outage?",
        "Nobody on {place} has internet {time}",
        "Lost all connection {time}, my whole street is affected",
        "Service is out across {place} {time}",
        "Power is fine but no internet or tv anywhere in {place}",
    ],
    "technical": [
        "My internet is really slow {time}",
        "Wifi keeps dropping every few minutes {time}",
        "Router lights are blinking orange {time}",
        "TV box shows a no signal error {time}",
        "Video calls freeze and lag {time}",
        "Streaming keeps stopping to load {time}",
        "Getting much lower speeds than my plan {time}",
        "Wifi won't connect on my laptop {time}",
    ],
    "billing": [
        "I was charged twice this month",
        "Why did my bill go up?",
        "I need a refund for a wrong charge",
        "My payment failed, how do I pay my bill?",
        "There's a fee on my bill I don't recognise",
        "My invoice is wrong this month",
        "Can I change my payment date?",
        "You took money from my bank twice",
    ],
    "account": [
        "I forgot my password and can't log in",
        "How do I change the email on my account?",
        "I want to upgrade my plan",
        "Please cancel my subscription",
        "I can't log in to the app",
        "Reset my login please",
        "Update my address on my account",
        "Add another person to my account",
    ],
}

swaps = {"internet": "net", "you": "u", "twice": "2x", "please": "pls",
         "can't": "cant", "won't": "wont", "really": "rly"}  # common slang

def messify(text):  # make a ticket look like a real, rushed customer typed it
    if random.random() < 0.5:  # half the time, use slang
        for word, slang in swaps.items():
            if random.random() < 0.5:
                text = text.replace(word, slang)
    if random.random() < 0.5:  # half the time, all lowercase
        text = text.lower()
    if random.random() < 0.3:  # sometimes drop punctuation
        text = text.replace(",", "").replace("?", "").replace(".", "")
    if random.random() < 0.2:  # sometimes add an angry ending
        text = text + random.choice([" asap", " !!", " help", " fix this"])
    return text

rows = []  # empty list to collect tickets
for category, lines in templates.items():  # go through each category
    for _ in range(250):  # make 250 tickets per category
        text = random.choice(lines).format(place=random.choice(places), time=random.choice(times))
        text = messify(text)  # roughen it up
        urgency = "urgent" if category == "outage" else "normal"  # outages are urgent
        rows.append({"ticket": text, "category": category, "urgency": urgency})

df = pd.DataFrame(rows).sample(frac=1, random_state=42)  # make a table and shuffle it
df.to_csv("telecom_tickets.csv", index=False)  # save it as a file
print(df.head())  # show the first five tickets
print(df["category"].value_counts())  # count per category