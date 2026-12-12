import pandas as pd  # tables
from sklearn.model_selection import train_test_split  # splits data into practice and exam sets
from sklearn.feature_extraction.text import TfidfVectorizer  # turns words into numbers
from sklearn.linear_model import LogisticRegression  # the model that learns categories
from sklearn.pipeline import make_pipeline  # chains the two steps together
from sklearn.metrics import classification_report, accuracy_score  # scores how well it did
import joblib  # saves the trained model to a file

df = pd.read_csv("telecom_tickets.csv")  # load our tickets

X_train, X_test, y_train, y_test = train_test_split(  # 80% to learn from, 20% held back as an exam
    df["ticket"], df["category"], test_size=0.2, random_state=42, stratify=df["category"]
)

model = make_pipeline(
    TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5)),  # reads pieces of words, so typos still match
    LogisticRegression(max_iter=1000),  # learns which pieces mean which category
)
model.fit(X_train, y_train)  # learn from the practice tickets

print(classification_report(y_test, model.predict(X_test)))  # score on the easy exam

messy = pd.DataFrame([  # surprise exam: new wording the model has never seen
    ("whole neighbourhood has no connection rn", "outage"),
    ("everything went dark at 6pm, neighbours same", "outage"),
    ("no internet for anyone on our block", "outage"),
    ("videos keep buffering nonstop", "technical"),
    ("my modem keeps rebooting itself", "technical"),
    ("speed test shows 2mbps, paying for 500", "technical"),
    ("why am i paying more than last month", "billing"),
    ("got charged for something i never ordered", "billing"),
    ("card declined when paying my bill", "billing"),
    ("locked out of my account", "account"),
    ("need to update my phone number on file", "account"),
    ("how do i close my account", "account"),
], columns=["ticket", "category"])

guesses = model.predict(messy["ticket"])  # its guesses on the surprise exam
for ticket, right, guess in zip(messy["ticket"], messy["category"], guesses):
    mark = "OK  " if right == guess else "MISS"  # show which ones it got right
    print(mark, guess, "->", ticket)
print("Messy accuracy:", accuracy_score(messy["category"], guesses))  # score on the surprise exam

joblib.dump(model, "triage_model.joblib")  # save the trained model
print("Model saved")