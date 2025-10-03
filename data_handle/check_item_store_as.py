import json


def check_item_store_as():
    """Check if items can have their own store_as fields."""

    with open("../adjusted_suspension_adjust_split.json", "r") as f:
        data = json.load(f)

    print("=== CHECKING ITEMS WITH store_as ===")

    for step in data["flow"]:
        items = step.get("items", [])
        for item in items:
            if item.get("store_as"):
                print(
                    f"Step {step.get('id', 'unknown')}: item {item.get('name')} has store_as: {item.get('store_as')}"
                )


if __name__ == "__main__":
    check_item_store_as()
