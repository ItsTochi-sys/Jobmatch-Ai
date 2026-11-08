import json

path = r".\data\rematch_result.json"

with open(path, "r", encoding="utf-8") as file:
    data = json.load(file)

items = (
    data["before"]["matched"]
    + data["before"]["partial"]
    + data["before"]["missing"]
    + data["before"]["unknown"]
)

items = sorted(
    items,
    key=lambda item: int(item["requirement_id"].split("-")[1]),
)

print("=" * 70)
print("REMATCH REQUIREMENT IDS")
print("=" * 70)

for item in items:
    print(
        f"{item['requirement_id']} | "
        f"{item['status']} | "
        f"{item['requirement']}"
    )

print("=" * 70)
print(f"Total requirements: {len(items)}")
print("=" * 70)