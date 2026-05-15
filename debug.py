import requests
import json

API_BASE = "https://ekantipur.com/api/v1/entertainment"
# Fetch without any category filter
response = requests.get(API_BASE, params={"limit": 5}, timeout=15)
data = response.json()

print("Full API Response (first 2 items):")
print(json.dumps(data.get("data")[:2], indent=2, ensure_ascii=False))

print("\n\nAll unique categories in response:")
categories = set()
for item in data.get("data", []):
    categories.add(item.get("category"))
print(sorted(categories))
