
from agents.conversation_agent import run_conversation

test_messages = [
    "Generate a report",
    "Correlate evidence",
    "Extract email addresses and IP addresses",
    "Show investigation evidence",
    "Hello, what can you do?",
]

print("Testing Conversation Management Agent")

for message in test_messages:
    result = run_conversation(message)

    print("\nUser:", message)
    print("Status:", result["status"])
    print("Intent:", result["intent"])
    print("Response:", result["response"])

print("\nAll test cases finished.")
