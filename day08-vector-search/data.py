# Small dataset used by the embedding / FAISS / Chroma scripts.
# The pairs come from the examples in the reading material:
#   "automobile repair" vs "car maintenance", "affordable laptops" vs
#   "budget-friendly notebooks", "reset my password", "side effects of smoking",
# plus the Apple fruit vs Apple company example from the video.

documents = [
    {"id": "doc1", "topic": "fruit", "text": "I ate a fresh apple with my breakfast this morning"},
    {"id": "doc2", "topic": "fruit", "text": "Bananas and oranges are healthy fruits full of vitamins"},
    {"id": "doc3", "topic": "tech", "text": "Apple launched a new iPhone and MacBook at its event"},
    {"id": "doc4", "topic": "tech", "text": "Microsoft and Google are competing in cloud computing"},
    {"id": "doc5", "topic": "shopping", "text": "Budget-friendly notebooks for students under 500 dollars"},
    {"id": "doc6", "topic": "shopping", "text": "Premium gaming PCs with the latest graphics cards"},
    {"id": "doc7", "topic": "cars", "text": "Car maintenance tips: change the oil and check tyre pressure"},
    {"id": "doc8", "topic": "cars", "text": "The new electric SUV has a range of 400 km"},
    {"id": "doc9", "topic": "support", "text": "Forgot your login? Use the 'Forgot password' link to set a new one"},
    {"id": "doc10", "topic": "health", "text": "Lung damage and heart disease are linked to tobacco use"},
]

texts = [d["text"] for d in documents]

# Queries where the best document shares (almost) no words with the query
queries = [
    "affordable laptops",
    "automobile repair",
    "how do I reset my password",
    "side effects of smoking",
    "apple fruit",
    "apple company products",
]
