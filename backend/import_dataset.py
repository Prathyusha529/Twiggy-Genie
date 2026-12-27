
import json
import os
import pymysql

from pathlib import Path
from dotenv import load_dotenv

# 1. Load environment variables
BASE_DIR = Path(__file__).resolve().parent
DATASET_DIR = BASE_DIR.parent / "dataset"

load_dotenv(BASE_DIR / ".env")

# 2. Connect to MySQL
connection = pymysql.connect(
    host=os.getenv("MYSQL_HOST"),
    user=os.getenv("MYSQL_USER"),
    password=os.getenv("MYSQL_PASSWORD"),
    database=os.getenv("MYSQL_DATABASE"),
    port=int(os.getenv("MYSQL_PORT", 3306)),
    cursorclass=pymysql.cursors.DictCursor
)

try:
    with open(DATASET_DIR / "restaurants.json",
              "r", encoding="utf-8") as file:
        restaurants = json.load(file)

    with open(DATASET_DIR / "dishes.json",
              "r", encoding="utf-8") as file:
        dishes = json.load(file)

    cursor = connection.cursor()

    connection.begin()

    # 3. Insert restaurants
    restaurant_query = """
        INSERT INTO restaurants
        (external_id, restaurant_name, city, cuisine,
         description, latitude, longitude, rating,
         open_hours, is_open, price_band)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            restaurant_name = VALUES(restaurant_name),
            city = VALUES(city),
            cuisine = VALUES(cuisine),
            description = VALUES(description),
            latitude = VALUES(latitude),
            longitude = VALUES(longitude),
            rating = VALUES(rating),
            open_hours = VALUES(open_hours),
            is_open = VALUES(is_open),
            price_band = VALUES(price_band)
    """

    for restaurant in restaurants:
        cursor.execute(restaurant_query, (
            restaurant["id"],
            restaurant["name"],
            restaurant["city"],
            restaurant["cuisine"],
            restaurant["description"],
            restaurant["lat"],
            restaurant["lng"],
            restaurant["rating"],
            restaurant["open_hours"],
            restaurant["is_open"],
            restaurant["price_band"]
        ))

    print("Restaurants imported:", len(restaurants))

    # 4. Fetch restaurant ID mapping
    cursor.execute("""
        SELECT restaurant_id, external_id
        FROM restaurants
    """)

    restaurant_map = {
        row["external_id"]: row["restaurant_id"]
        for row in cursor.fetchall()
    }

    # 5. Insert allergen records
    allergen_names = sorted({
        allergen
        for dish in dishes
        for allergen in dish["allergens"]
    })

    for allergen in allergen_names:
        cursor.execute("""
            INSERT INTO allergens (allergen_name)
            VALUES (%s)
            ON DUPLICATE KEY UPDATE
                allergen_name = VALUES(allergen_name)
        """, (allergen,))

    # 6. Fetch allergen ID mapping
    cursor.execute("""
        SELECT allergen_id, allergen_name
        FROM allergens
    """)

    allergen_map = {
        row["allergen_name"]: row["allergen_id"]
        for row in cursor.fetchall()
    }

    # 7. Insert dishes
    dish_query = """
        INSERT INTO dishes
        (external_id, restaurant_id, dish_name,
         food_type, is_jain_friendly, spice_level,
         price, prep_time, rating)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            restaurant_id = VALUES(restaurant_id),
            dish_name = VALUES(dish_name),
            food_type = VALUES(food_type),
            is_jain_friendly = VALUES(is_jain_friendly),
            spice_level = VALUES(spice_level),
            price = VALUES(price),
            prep_time = VALUES(prep_time),
            rating = VALUES(rating)
    """

    for dish in dishes:

        restaurant_id = restaurant_map.get(
            dish["restaurant_id"]
        )

        if restaurant_id is None:
            raise ValueError(
                f"Restaurant missing: {dish['restaurant_id']}"
            )

        cursor.execute(dish_query, (
            dish["id"],
            restaurant_id,
            dish["name"],
            dish["veg_type"],
            dish["jain_friendly"],
            max(1,dish["spice_level"]),
            dish["price"],
            dish["prep_minutes"],
            dish["rating"]
        ))

    print("Dishes imported:", len(dishes))

    # 8. Rebuild dish-allergen relationships
    cursor.execute("DELETE FROM dish_allergens")

    cursor.execute("""
        SELECT dish_id, external_id
        FROM dishes
    """)

    dish_map = {
        row["external_id"]: row["dish_id"]
        for row in cursor.fetchall()
    }

    allergen_query = """
        INSERT INTO dish_allergens
        (dish_id, allergen_id)
        VALUES (%s, %s)
    """

    allergen_links = []

    for dish in dishes:
        dish_id = dish_map[dish["id"]]

        for allergen in dish["allergens"]:
            allergen_id = allergen_map[allergen]

            allergen_links.append(
                (dish_id, allergen_id)
            )

    if allergen_links:
        cursor.executemany(
            allergen_query,
            allergen_links
        )

    print("Allergens imported:", len(allergen_names))
    print("Dish-allergen links:", len(allergen_links))

    # 9. Commit transaction
    connection.commit()

    print("\nDataset imported successfully!")

except Exception as error:
    connection.rollback()
    print("\nImport failed:", error)
    print("All changes rolled back.")

finally:
    connection.close()
