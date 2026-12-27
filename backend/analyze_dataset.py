
import json
import os

DATASET_FOLDER = "../dataset"

with open(os.path.join(DATASET_FOLDER, "dishes.json"),
          "r", encoding="utf-8") as file:
    dishes = json.load(file)

with open(os.path.join(DATASET_FOLDER, "restaurants.json"),
          "r", encoding="utf-8") as file:
    restaurants = json.load(file)

# Check food types
food_types = set(d["veg_type"] for d in dishes)

print("\nFood types:")
print(food_types)

# Check all allergens
allergen_names = set()

for dish in dishes:
    for allergen in dish["allergens"]:
        allergen_names.add(allergen)

print("\nAllergens:")
print(sorted(allergen_names))

# Check restaurant relationships
restaurant_ids = set(r["id"] for r in restaurants)

missing = [
    d["restaurant_id"]
    for d in dishes
    if d["restaurant_id"] not in restaurant_ids
]

print("\nTotal restaurants:", len(restaurants))
print("Total dishes:", len(dishes))
print("Unique food types:", len(food_types))
print("Unique allergens:", len(allergen_names))
print("Missing restaurant references:", len(missing))

# Check missing fields
print("\nMissing required dish fields:")

required_fields = [
    "id", "restaurant_id", "name", "veg_type",
    "jain_friendly", "spice_level", "allergens",
    "price", "prep_minutes", "rating"
]

for field in required_fields:
    count = sum(1 for d in dishes if field not in d)
    print(field, ":", count)

# Check spice level range
print("\nSpice level validation:")

spice_levels = [d["spice_level"] for d in dishes]

print("Minimum spice level:", min(spice_levels))
print("Maximum spice level:", max(spice_levels))

print("\nInvalid spice levels:")

invalid_count = 0

for d in dishes:
    if not 1 <= d["spice_level"] <= 5:
        print(
            "Dish ID:", d["id"],
            "| Name:", d["name"],
            "| Spice level:", d["spice_level"]
        )
        invalid_count += 1

print("Total invalid records:", invalid_count)