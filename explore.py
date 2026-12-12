from datasets import load_dataset # Tool that allows us to load datasets from the Hugging Face Hub
import pandas as pd # Tool for data manipulation and analysis

data = load_dataset("bitext/Bitext-customer-support-llm-chatbot-training-dataset") # Load the dataset from the Hugging Face Hub
df = pd.DataFrame(data["train"]) # Convert the dataset to a pandas DataFrame for easier manipulation and analysis

print(df.head()) # Print the first 5 rows of the DataFrame to get an overview of the data
print(df["category"].value_counts()) # Print the counts of unique values in the "category" column to understand the distribution of categories in the dataset