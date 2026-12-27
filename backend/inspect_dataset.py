
import os
import json
import csv

DATASET_FOLDER = "../dataset"

print("\n========== DATASET FILES ==========\n")

for filename in os.listdir(DATASET_FOLDER):

    file_path = os.path.join(DATASET_FOLDER, filename)

    print("File:", filename)

    if filename.endswith(".json"):

        with open(file_path, "r", encoding="utf-8") as file:
            data = json.load(file)

        print("Format: JSON")
        print("Data type:", type(data).__name__)

        if isinstance(data, list):
            print("Total records:", len(data))

            if data:
                print("Available fields:")
                print(list(data[0].keys()))
                print("First record:")
                print(json.dumps(data[0], indent=4))

        elif isinstance(data, dict):
            print("Available keys:", list(data.keys()))
            print("Sample data:")
            print(json.dumps(data, indent=4)[:2000])

    elif filename.endswith(".csv"):

        with open(file_path, "r", encoding="utf-8-sig") as file:
            reader = csv.DictReader(file)

            print("Format: CSV")
            print("Columns:", reader.fieldnames)

            first_record = next(reader, None)
            print("First record:", first_record)

    print("-" * 50)
