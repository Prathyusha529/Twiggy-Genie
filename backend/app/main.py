
import uuid
import secrets
import hashlib
import json
import re

from app.auth import create_access_token
from app.ai_service import generate_ai_response

from fastapi.middleware.cors import CORSMiddleware
from fastapi import Request

from typing import Literal
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text

from fastapi import Depends
from app.dependencies import get_current_user

from app.database import engine, test_db_connection
from app.auth import create_access_token

from datetime import datetime, timedelta, timezone

app = FastAPI(
    title="Twiggy Genie API",
    description="Food ordering API powered by AI and MCP",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class AIChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)

class FoodRecommendationRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    max_price: float | None = Field(default=None, gt=0)
    min_spice_level: int | None = Field(default=None, ge=1, le=5)
    max_spice_level: int | None = Field(default=None, ge=1, le=5)

# User profile request model
class UserProfile(BaseModel):
    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[str] = []
    city: str = Field(min_length=1)
    budget: float = Field(gt=0)


class CartItemRequest(BaseModel):
    dish_id: int
    quantity: int = Field(gt=0, le=20)

class UpdateCartItemRequest(BaseModel):
    quantity: int = Field(gt=0, le=20)


class OrderPreviewRequest(BaseModel):
    address_id: int

class PlaceOrderRequest(BaseModel):
    confirmation_id: str
    budget_confirmation: bool = False
    extra_confirmation: bool = False

class OrderStatusUpdateRequest(BaseModel):
    next_status: Literal[
        "ACCEPTED",
        "PREPARING",
        "OUT_FOR_DELIVERY",
        "DELIVERED"
    ]

# Home API
@app.get("/")
def home():
    return {
        "message": "Welcome to Twiggy Genie API!"
    }


# Health check
@app.get("/health")
def health_check():
    return {
        "status": "API is running"
    }


# Database health check
@app.get("/health/db")
def database_health():
    try:
        result = test_db_connection()

        return {
            "status": "Database connected successfully",
            "test_result": result
        }

    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Database connection failed"
        )


# Generate user token
@app.post("/api/eval/token")
def generate_user_token(profile: UserProfile):

    # Normalize allergen names
    requested_allergens = list({
        allergen.strip().lower()
        for allergen in profile.allergens
        if allergen.strip()
    })

    try:
        with engine.begin() as connection:

            # Fetch available allergens
            rows = connection.execute(
                text("SELECT allergen_id, allergen_name FROM allergens")
            ).mappings().all()

            allergen_map = {
                row["allergen_name"]: row["allergen_id"]
                for row in rows
            }

            # Reject unknown allergens
            unknown = [
                allergen for allergen in requested_allergens
                if allergen not in allergen_map
            ]

            if unknown:
                raise HTTPException(
                    status_code=400,
                    detail=f"Unknown allergens: {unknown}"
                )

            # Generate unique evaluation user details
            unique_id = str(uuid.uuid4())

            email = f"eval-{unique_id}@twiggy-genie.local"

            temporary_password = secrets.token_urlsafe(32)
            password_hash = hashlib.sha256(
                temporary_password.encode()
            ).hexdigest()

            # Insert user
            result = connection.execute(
                text("""
                    INSERT INTO users
                    (name, email, password_hash, diet, city, default_budget)
                    VALUES
                    (:name, :email, :password_hash, :diet, :city, :budget)
                """),
                {
                    "name": "Evaluation User",
                    "email": email,
                    "password_hash": password_hash,
                    "diet": profile.diet,
                    "city": profile.city.strip(),
                    "budget": profile.budget
                }
            )

            user_id = result.lastrowid

            # Save user allergen restrictions
            for allergen in requested_allergens:
                connection.execute(
                    text("""
                        INSERT INTO user_allergens
                        (user_id, allergen_id)
                        VALUES (:user_id, :allergen_id)
                    """),
                    {
                        "user_id": user_id,
                        "allergen_id": allergen_map[allergen]
                    }
                )

        # Generate JWT token
        token = create_access_token(user_id)

        return {
            "token": token
        }

    except HTTPException:
        raise

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"User creation failed: {str(error)}"
        )

# Protected user profile API
@app.get("/api/profile")
def get_profile(user: dict = Depends(get_current_user)):

    return {
        "message": "Authentication successful",
        "user": user
    }

# Get restaurants with filters
@app.get("/api/restaurants")
def get_restaurants(
    city: str = None,
    cuisine: str = None,
    open_only: bool = False,
    min_rating: float=0,
    max_price_band: int = None
):

    query = """
        SELECT
            restaurant_id,
            restaurant_name,
            description,
            cuisine,
            city,
            rating,
            is_open,
            open_hours,
            price_band
        FROM restaurants
        WHERE 1=1
    """

    params = {}

    if city:
        query += " AND city = :city"
        params["city"] = city

    if cuisine:
        query += " AND cuisine = :cuisine"
        params["cuisine"] = cuisine

    if open_only:
        query += " AND is_open = 1"

    if min_rating > 0:
        query += " AND rating >= :min_rating"
        params["min_rating"] = min_rating

    if max_price_band is not None:
        query += " AND price_band <= :max_price_band"
        params["max_price_band"] = max_price_band

    query += " ORDER BY rating DESC LIMIT 20"

    with engine.connect() as connection:
        result = connection.execute(
            text(query),
            params
        ).mappings().all()

    return {
        "count": len(result),
        "restaurants": [dict(row) for row in result]
    }



# Get restaurant menu with diet and allergen filters
@app.get("/api/restaurants/{restaurant_id}/menu")
def get_restaurant_menu(
    restaurant_id: int,
    max_price: float = None,
    min_rating: float = 0,
    jain_only: bool = False,
    user: dict = Depends(get_current_user)
):

    query = """
        SELECT
            d.dish_id,
            d.restaurant_id,
            d.dish_name,
            d.description,
            d.cuisine,
            d.food_type,
            d.is_jain_friendly,
            d.spice_level,
            d.price,
            d.prep_time,
            d.rating
        FROM dishes d
        WHERE d.restaurant_id = :restaurant_id
          AND d.is_available = 1

          AND NOT EXISTS (
              SELECT 1
              FROM dish_allergens da
              JOIN user_allergens ua
                  ON da.allergen_id = ua.allergen_id
              WHERE da.dish_id = d.dish_id
                AND ua.user_id = :user_id
          )
    """

    params = {
        "restaurant_id": restaurant_id,
        "user_id": user["user_id"]
    }

    # Apply user's dietary preference
    if user["diet"] == "veg":
        query += " AND d.food_type = 'veg'"

    elif user["diet"] == "eggetarian":
        query += " AND d.food_type IN ('veg', 'egg')"

    elif user["diet"] == "jain":
        query += """
            AND d.food_type = 'veg'
            AND d.is_jain_friendly = 1
        """

    # Apply optional Jain filter
    if jain_only and user["diet"] != "jain":
        query += """
            AND d.food_type = 'veg'
            AND d.is_jain_friendly = 1
        """

    # Apply maximum price
    if max_price is not None:
        query += " AND d.price <= :max_price"
        params["max_price"] = max_price

    # Apply minimum rating
    if min_rating > 0:
        query += " AND d.rating >= :min_rating"
        params["min_rating"] = min_rating

    query += " ORDER BY d.rating DESC LIMIT 50"

    with engine.connect() as connection:
        result = connection.execute(
            text(query),
            params
        ).mappings().all()

    return {
        "count": len(result),
        "menu": [dict(row) for row in result]
    }




# Add dish to cart
@app.post("/api/cart/add")
def add_to_cart(
    item: CartItemRequest,
    user: dict = Depends(get_current_user)
):

    user_id = user["user_id"]

    with engine.begin() as connection:

        # 1. Check whether dish exists and restaurant is open
        dish = connection.execute(
            text("""
                SELECT
                    d.dish_id,
                    d.food_type,
                    d.is_jain_friendly,
                    d.price,
                    d.is_available,
                    r.restaurant_id,
                    r.is_open
                FROM dishes d
                JOIN restaurants r
                    ON d.restaurant_id = r.restaurant_id
                WHERE d.dish_id = :dish_id
            """),
            {"dish_id": item.dish_id}
        ).mappings().first()

        if dish is None:
            raise HTTPException(
                status_code=404,
                detail="Dish not found"
            )

        if not dish["is_available"]:
            raise HTTPException(
                status_code=400,
                detail="Dish is not available"
            )

        if not dish["is_open"]:
            raise HTTPException(
                status_code=400,
                detail="Restaurant is currently closed"
            )

        # 2. Check user's dietary preference
        diet = user["diet"]
        food_type = dish["food_type"]

        if diet == "veg" and food_type != "veg":
            raise HTTPException(
                status_code=400,
                detail="This dish does not match your vegetarian diet"
            )

        if diet == "eggetarian" and food_type == "nonveg":
            raise HTTPException(
                status_code=400,
                detail="Non-vegetarian dishes are not allowed"
            )

        if diet == "jain" and (
            food_type != "veg" or not dish["is_jain_friendly"]
        ):
            raise HTTPException(
                status_code=400,
                detail="This dish does not match your Jain diet"
            )

        # 3. Check user's allergens
        allergen_match = connection.execute(
            text("""
                SELECT COUNT(*)
                FROM dish_allergens da
                JOIN user_allergens ua
                    ON da.allergen_id = ua.allergen_id
                WHERE da.dish_id = :dish_id
                  AND ua.user_id = :user_id
            """),
            {
                "dish_id": item.dish_id,
                "user_id": user_id
            }
        ).scalar()

        if allergen_match > 0:
            raise HTTPException(
                status_code=400,
                detail="Dish contains an allergen from your profile"
            )

        # 4. Find an existing active cart
        cart = connection.execute(
            text("""
                SELECT cart_id, restaurant_id
                FROM carts
                WHERE user_id = :user_id
                  AND cart_status = 'active'
                ORDER BY cart_id DESC
                LIMIT 1
                FOR UPDATE
            """),
            {"user_id": user_id}
        ).mappings().first()

        if cart and cart["restaurant_id"] != dish["restaurant_id"]:
            cart_item_count = connection.execute(
                text("""
                    SELECT COUNT(*)
                    FROM cart_items
                    WHERE cart_id = :cart_id
                """),
                {"cart_id": cart["cart_id"]}
            ).scalar()

            if cart_item_count == 0:
                connection.execute(
                    text("""
                        UPDATE carts
                        SET restaurant_id = :restaurant_id
                        WHERE cart_id = :cart_id
                    """),
                    {
                        "restaurant_id": dish["restaurant_id"],
                        "cart_id": cart["cart_id"]
                    }
                )
            else:
                raise HTTPException(
                    status_code=400,
                    detail="Your active cart belongs to another restaurant. Please clear or checkout that cart first."
                )

        # 5. Create a cart if one does not exist
        if cart is None:

            result = connection.execute(
                text("""
                    INSERT INTO carts (
                        user_id,
                        restaurant_id,
                        cart_status
                    )
                    VALUES (
                        :user_id,
                        :restaurant_id,
                        'active'
                    )
                """),
                {
                    "user_id": user_id,
                    "restaurant_id": dish["restaurant_id"]
                }
            )

            cart_id = result.lastrowid

        else:
            cart_id = cart["cart_id"]

        # 6. Check whether dish already exists in cart
        existing_item = connection.execute(
            text("""
                SELECT cart_item_id, quantity
                FROM cart_items
                WHERE cart_id = :cart_id
                  AND dish_id = :dish_id
            """),
            {
                "cart_id": cart_id,
                "dish_id": item.dish_id
            }
        ).mappings().first()

        if existing_item:

            new_quantity = existing_item["quantity"] + item.quantity

            if new_quantity > 20:
                raise HTTPException(
                    status_code=400,
                    detail="Maximum quantity allowed is 20"
                )

            connection.execute(
                text("""
                    UPDATE cart_items
                    SET quantity = :quantity,
                        unit_price = :unit_price
                    WHERE cart_item_id = :cart_item_id
                """),
                {
                    "quantity": new_quantity,
                    "unit_price": dish["price"],
                    "cart_item_id": existing_item["cart_item_id"]
                }
            )

        else:

            connection.execute(
                text("""
                    INSERT INTO cart_items (
                        cart_id,
                        dish_id,
                        quantity,
                        unit_price
                    )
                    VALUES (
                        :cart_id,
                        :dish_id,
                        :quantity,
                        :unit_price
                    )
                """),
                {
                    "cart_id": cart_id,
                    "dish_id": item.dish_id,
                    "quantity": item.quantity,
                    "unit_price": dish["price"]
                }
            )

        # 7. Update cart timestamp
        connection.execute(
            text("""
                UPDATE carts
                SET updated_at = CURRENT_TIMESTAMP
                WHERE cart_id = :cart_id
            """),
            {"cart_id": cart_id}
        )

    return {
        "message": "Dish added to cart successfully",
        "cart_id": cart_id,
        "dish_id": item.dish_id,
        "quantity_added": item.quantity
    }


# Update cart item quantity
@app.put("/api/cart/update/{cart_item_id}")
def update_cart_item(
    cart_item_id: int,
    item: UpdateCartItemRequest,
    user: dict = Depends(get_current_user)
):

    with engine.begin() as connection:

        # Find the cart item belonging to the current user
        cart_item = connection.execute(
            text("""
                SELECT ci.cart_item_id
                FROM cart_items ci
                JOIN carts c ON ci.cart_id = c.cart_id
                WHERE ci.cart_item_id = :cart_item_id
                  AND c.user_id = :user_id
                  AND c.cart_status = 'active'
            """),
            {
                "cart_item_id": cart_item_id,
                "user_id": user["user_id"]
            }
        ).mappings().first()

        if cart_item is None:
            raise HTTPException(
                status_code=404,
                detail="Cart item not found"
            )

        # Update quantity
        connection.execute(
            text("""
                UPDATE cart_items
                SET quantity = :quantity
                WHERE cart_item_id = :cart_item_id
            """),
            {
                "quantity": item.quantity,
                "cart_item_id": cart_item_id
            }
        )

    return {
        "message": "Cart item quantity updated successfully",
        "cart_item_id": cart_item_id,
        "new_quantity": item.quantity
    }



# Remove item from cart
@app.delete("/api/cart/remove/{cart_item_id}")
def remove_cart_item(
    cart_item_id: int,
    user: dict = Depends(get_current_user)
):

    with engine.begin() as connection:

        # Check whether cart item belongs to current user
        cart_item = connection.execute(
            text("""
                SELECT ci.cart_item_id
                FROM cart_items ci
                JOIN carts c ON ci.cart_id = c.cart_id
                WHERE ci.cart_item_id = :cart_item_id
                  AND c.user_id = :user_id
                  AND c.cart_status = 'active'
            """),
            {
                "cart_item_id": cart_item_id,
                "user_id": user["user_id"]
            }
        ).mappings().first()

        if cart_item is None:
            raise HTTPException(
                status_code=404,
                detail="Cart item not found"
            )

        # Delete cart item
        connection.execute(
            text("""
                DELETE FROM cart_items
                WHERE cart_item_id = :cart_item_id
            """),
            {"cart_item_id": cart_item_id}
        )

    return {
        "message": "Cart item removed successfully",
        "cart_item_id": cart_item_id
    }


# Preview order before confirmation
@app.post("/api/orders/preview")
def preview_order(
    request: OrderPreviewRequest,
    user: dict = Depends(get_current_user)
):

    user_id = user["user_id"]

    with engine.begin() as connection:

        # 1. Validate delivery address
        address = connection.execute(
            text("""
                SELECT address_id, address_line, city, pincode
                FROM addresses
                WHERE address_id = :address_id
                  AND user_id = :user_id
            """),
            {
                "address_id": request.address_id,
                "user_id": user_id
            }
        ).mappings().first()

        if address is None:
            raise HTTPException(
                status_code=404,
                detail="Delivery address not found"
            )

        # 2. Get active cart
        cart = connection.execute(
            text("""
                SELECT cart_id, restaurant_id
                FROM carts
                WHERE user_id = :user_id
                  AND cart_status = 'active'
                ORDER BY cart_id DESC
                LIMIT 1
                FOR UPDATE
            """),
            {"user_id": user_id}
        ).mappings().first()

        if cart is None:
            raise HTTPException(
                status_code=400,
                detail="Your cart is empty"
            )

        # 3. Get cart items and validate dishes
        items = connection.execute(
            text("""
                SELECT
                    ci.dish_id,
                    d.dish_name,
                    d.price,
                    d.food_type,
                    d.is_jain_friendly,
                    d.is_available,
                    r.is_open,
                    ci.quantity
                FROM cart_items ci
                JOIN dishes d ON ci.dish_id = d.dish_id
                JOIN restaurants r
                    ON d.restaurant_id = r.restaurant_id
                WHERE ci.cart_id = :cart_id ORDER BY ci.dish_id
            """),
            {"cart_id": cart["cart_id"]}
        ).mappings().all()

        if not items:
            raise HTTPException(
                status_code=400,
                detail="Your cart has no items"
            )

        # 4. Validate restaurant availability
        if not items[0]["is_open"]:
            raise HTTPException(
                status_code=400,
                detail="Restaurant is currently closed"
            )

        subtotal = 0
        item_details = []

        for item in items:

            if not item["is_available"]:
                raise HTTPException(
                    status_code=400,
                    detail=f"{item['dish_name']} is unavailable"
                )

            # Validate diet
            if user["diet"] == "veg" and item["food_type"] != "veg":
                raise HTTPException(
                    status_code=400,
                    detail="Cart contains a non-vegetarian dish"
                )

            if user["diet"] == "eggetarian" and item["food_type"] == "nonveg":
                raise HTTPException(
                    status_code=400,
                    detail="Cart contains a non-vegetarian dish"
                )

            if user["diet"] == "jain" and (
                item["food_type"] != "veg"
                or not item["is_jain_friendly"]
            ):
                raise HTTPException(
                    status_code=400,
                    detail="Cart contains a dish that does not match your Jain diet"
                )

            # Validate allergens
            allergen_match = connection.execute(
                text("""
                    SELECT COUNT(*)
                    FROM dish_allergens da
                    JOIN user_allergens ua
                        ON da.allergen_id = ua.allergen_id
                    WHERE da.dish_id = :dish_id
                      AND ua.user_id = :user_id
                """),
                {
                    "dish_id": item["dish_id"],
                    "user_id": user_id
                }
            ).scalar()

            if allergen_match > 0:
                raise HTTPException(
                    status_code=400,
                    detail=f"{item['dish_name']} contains an allergen from your profile"
                )

            # Calculate subtotal
            line_total = float(item["price"]) * item["quantity"]
            subtotal += line_total

            item_details.append({
                "dish_id": item["dish_id"],
                "dish_name": item["dish_name"],
                "quantity": item["quantity"],
                "unit_price": float(item["price"]),
                "total_price": line_total
            })

        # 5. Calculate total
        delivery_charge = 0
        total_amount = subtotal + delivery_charge
        user_budget = float(user["default_budget"])
        budget_exceeded = total_amount > user_budget

        # 6. Create cart snapshot hash
        snapshot_data = "|".join(
            f"{item['dish_id']}:{item['quantity']}:{item['price']}"
            for item in items
        )

        cart_snapshot_hash = hashlib.sha256(
            snapshot_data.encode()
        ).hexdigest()

        # 7. Generate confirmation ID
        confirmation_id = str(uuid.uuid4())

        expires_at = datetime.now(timezone.utc) + timedelta(minutes=10)

        connection.execute(
            text("""
                INSERT INTO order_confirmations (
                    confirmation_id,
                    user_id,
                    cart_id,
                    address_id,
                    cart_snapshot_hash,
                    expires_at
                )
                VALUES (
                    :confirmation_id,
                    :user_id,
                    :cart_id,
                    :address_id,
                    :cart_snapshot_hash,
                    :expires_at
                )
            """),
            {
                "confirmation_id": confirmation_id,
                "user_id": user_id,
                "cart_id": cart["cart_id"],
                "address_id": request.address_id,
                "cart_snapshot_hash": cart_snapshot_hash,
                "expires_at": expires_at.replace(tzinfo=None)
            }
        )

    return {
        "message": "Order preview generated successfully",
        "confirmation_id": confirmation_id,
        "expires_at": expires_at.isoformat(),
        "restaurant_id": cart["restaurant_id"],
        "delivery_address": dict(address),
        "items": item_details,
        "subtotal": round(subtotal, 2),
        "delivery_charge": delivery_charge,
        "total_amount": round(total_amount, 2),
        "user_budget": user_budget,
        "budget_exceeded": budget_exceeded,
        "budget_warning": (
            f"Order total exceeds your budget of ₹{user_budget}"
            if budget_exceeded else None
        ),
        "requires_confirmation": True,
        "requires_extra_confirmation": total_amount > 2000,
        "extra_confirmation_message": (
            "Your order exceeds ₹2,000. Please provide additional confirmation."
            if total_amount > 2000 else None
        )
    }



# Place order after explicit confirmation
@app.post("/api/orders/place")
def place_order(
    request: PlaceOrderRequest,
    user: dict = Depends(get_current_user)
):

    user_id = user["user_id"]

    with engine.begin() as connection:

        # 1. Find and lock the confirmation
        confirmation = connection.execute(
            text("""
                SELECT
                    confirmation_id,
                    cart_id,
                    address_id,
                    cart_snapshot_hash,
                    expires_at,
                    used_at
                FROM order_confirmations
                WHERE confirmation_id = :confirmation_id
                  AND user_id = :user_id
                FOR UPDATE
            """),
            {
                "confirmation_id": request.confirmation_id,
                "user_id": user_id
            }
        ).mappings().first()

        if confirmation is None:
            raise HTTPException(
                status_code=404,
                detail="Invalid confirmation ID"
            )

        # 2. Check whether confirmation was already used
        if confirmation["used_at"] is not None:
            raise HTTPException(
                status_code=400,
                detail="This confirmation ID has already been used"
            )

        # 3. Check confirmation expiry
        now = datetime.now(timezone.utc).replace(tzinfo=None)

        if confirmation["expires_at"] <= now:
            raise HTTPException(
                status_code=400,
                detail="Order confirmation has expired. Please preview again."
            )

        # 4. Get the active cart
        cart = connection.execute(
            text("""
                SELECT cart_id, restaurant_id
                FROM carts
                WHERE cart_id = :cart_id
                  AND user_id = :user_id
                  AND cart_status = 'active'
                FOR UPDATE
            """),
            {
                "cart_id": confirmation["cart_id"],
                "user_id": user_id
            }
        ).mappings().first()

        if cart is None:
            raise HTTPException(
                status_code=400,
                detail="Active cart not found. Please preview your order again."
            )

        # 5. Get the saved delivery address
        address = connection.execute(
            text("""
                SELECT address_id, address_line, city, pincode
                FROM addresses
                WHERE address_id = :address_id
                  AND user_id = :user_id
            """),
            {
                "address_id": confirmation["address_id"],
                "user_id": user_id
            }
        ).mappings().first()

        if address is None:
            raise HTTPException(
                status_code=400,
                detail="Delivery address not found"
            )

                # 6. Get cart items and restaurant availability
        items = connection.execute(
            text("""
                SELECT
                    ci.dish_id,
                    ci.quantity,
                    d.dish_name,
                    d.price,
                    d.food_type,
                    d.is_jain_friendly,
                    d.is_available,
                    r.is_open
                FROM cart_items ci
                JOIN dishes d
                    ON ci.dish_id = d.dish_id
                JOIN restaurants r
                    ON d.restaurant_id = r.restaurant_id
                WHERE ci.cart_id = :cart_id
                ORDER BY ci.dish_id
            """),
            {"cart_id": cart["cart_id"]}
        ).mappings().all()

        if not items:
            raise HTTPException(
                status_code=400,
                detail="Your cart is empty"
            )

        # 7. Validate restaurant
        if not items[0]["is_open"]:
            raise HTTPException(
                status_code=400,
                detail="Restaurant is currently closed"
            )

        subtotal = 0
        snapshot_data = []

        # 8. Validate every dish
        for item in items:

            if not item["is_available"]:
                raise HTTPException(
                    status_code=400,
                    detail=f"{item['dish_name']} is unavailable"
                )

            if user["diet"] == "veg" and item["food_type"] != "veg":
                raise HTTPException(
                    status_code=400,
                    detail="Cart contains a non-vegetarian dish"
                )

            if user["diet"] == "eggetarian" and item["food_type"] == "nonveg":
                raise HTTPException(
                    status_code=400,
                    detail="Cart contains a non-vegetarian dish"
                )

            if user["diet"] == "jain" and (
                item["food_type"] != "veg"
                or not item["is_jain_friendly"]
            ):
                raise HTTPException(
                    status_code=400,
                    detail="Cart contains a dish that does not match your Jain diet"
                )

            # Check allergens
            allergen_match = connection.execute(
                text("""
                    SELECT COUNT(*)
                    FROM dish_allergens da
                    JOIN user_allergens ua
                        ON da.allergen_id = ua.allergen_id
                    WHERE da.dish_id = :dish_id
                      AND ua.user_id = :user_id
                """),
                {
                    "dish_id": item["dish_id"],
                    "user_id": user_id
                }
            ).scalar()

            if allergen_match > 0:
                raise HTTPException(
                    status_code=400,
                    detail=f"{item['dish_name']} contains an allergen from your profile"
                )

            # Calculate subtotal
            line_total = float(item["price"]) * item["quantity"]
            subtotal += line_total

            snapshot_data.append(
                f"{item['dish_id']}:{item['quantity']}:{item['price']}"
            )
        

                # 9. Verify cart snapshot
        cart_snapshot_hash = hashlib.sha256(
            "|".join(snapshot_data).encode()
        ).hexdigest()

        if cart_snapshot_hash != confirmation["cart_snapshot_hash"]:
            raise HTTPException(
                status_code=400,
                detail="Cart has changed since preview. Please preview again."
            )

        # 10. Calculate total and check budget
        delivery_charge = 0
        total_amount = subtotal + delivery_charge

        user_budget = float(user["default_budget"])

        if total_amount > user_budget and not request.budget_confirmation:
            raise HTTPException(
                status_code=400,
                detail="Order exceeds your budget. Please provide explicit budget confirmation."
            )

        # 11. Require extra confirmation above ₹2,000
        if total_amount > 2000 and not request.extra_confirmation:
            raise HTTPException(
                status_code=400,
                detail="Order exceeds ₹2,000. Additional confirmation is required."
            )

                # 12. Save the delivery address snapshot
        address_snapshot = json.dumps(dict(address))

        # 13. Create the order
        order_result = connection.execute(
            text("""
                INSERT INTO orders (
                    user_id,
                    restaurant_id,
                    address_id,
                    delivery_address_snapshot,
                    total_amount
                )
                VALUES (
                    :user_id,
                    :restaurant_id,
                    :address_id,
                    :delivery_address_snapshot,
                    :total_amount
                )
            """),
            {
                "user_id": user_id,
                "restaurant_id": cart["restaurant_id"],
                "address_id": address["address_id"],
                "delivery_address_snapshot": address_snapshot,
                "total_amount": total_amount
            }
        )

        order_id = order_result.lastrowid


        # 14. Insert initial order status history
        connection.execute(
            text("""
                INSERT INTO order_status_history (
                    order_id,
                    status
                )
                VALUES (
                    :order_id,
                    'PLACED'
                )
            """),
            {"order_id": order_id}
        )


        # 14. Save individual order items
        for item in items:
            connection.execute(
                text("""
                    INSERT INTO order_items (
                        order_id,
                        dish_id,
                        dish_name,
                        quantity,
                        unit_price
                    )
                    VALUES (
                        :order_id,
                        :dish_id,
                        :dish_name,
                        :quantity,
                        :unit_price
                    )
                """),
                {
                    "order_id": order_id,
                    "dish_id": item["dish_id"],
                    "dish_name": item["dish_name"],
                    "quantity": item["quantity"],
                    "unit_price": item["price"]
                }
            )

        # 15. Mark confirmation as used
        connection.execute(
            text("""
                UPDATE order_confirmations
                SET used_at = CURRENT_TIMESTAMP
                WHERE confirmation_id = :confirmation_id
            """),
            {
                "confirmation_id": request.confirmation_id
            }
        )

        # 16. Mark cart as checked out
        connection.execute(
            text("""
                UPDATE carts
                SET cart_status = 'checked_out'
                WHERE cart_id = :cart_id
            """),
            {
                "cart_id": cart["cart_id"]
            }
        )

        return {
        "message": "Order placed successfully",
        "order_id": order_id,
        "order_status": "PLACED",
        "restaurant_id": cart["restaurant_id"],
        "delivery_address": dict(address),
        "items": [
            {
                "dish_id": item["dish_id"],
                "dish_name": item["dish_name"],
                "quantity": item["quantity"],
                "unit_price": float(item["price"])
            }
            for item in items
        ],
        "total_amount": round(total_amount, 2)
    }




# View user's active cart
@app.get("/api/cart")
def view_cart(
    user: dict = Depends(get_current_user)
):

    user_id = user["user_id"]

    with engine.connect() as connection:

        # Find active cart
        cart = connection.execute(
            text("""
                SELECT
                    c.cart_id,
                    c.restaurant_id,
                    r.restaurant_name,
                    c.cart_status
                FROM carts c
                JOIN restaurants r
                    ON c.restaurant_id = r.restaurant_id
                WHERE c.user_id = :user_id
                  AND c.cart_status = 'active'
                ORDER BY c.cart_id DESC
                LIMIT 1
            """),
            {"user_id": user_id}
        ).mappings().first()

        if cart is None:
            return {
                "message": "Your cart is empty",
                "items": [],
                "subtotal": 0
            }

        # Get cart items
        items = connection.execute(
            text("""
                SELECT
                    ci.cart_item_id,
                    d.dish_id,
                    d.dish_name,
                    ci.quantity,
                    ci.unit_price,
                    (ci.quantity * ci.unit_price) AS total_price
                FROM cart_items ci
                JOIN dishes d
                    ON ci.dish_id = d.dish_id
                WHERE ci.cart_id = :cart_id
            """),
            {"cart_id": cart["cart_id"]}
        ).mappings().all()

        subtotal = sum(
            item["total_price"] for item in items
        )

    return {
        "cart_id": cart["cart_id"],
        "restaurant_id": cart["restaurant_id"],
        "restaurant_name": cart["restaurant_name"],
        "cart_status": cart["cart_status"],
        "items": [dict(item) for item in items],
        "subtotal": float(subtotal)
    }



@app.get("/api/orders/{order_id}")
def track_order(
    order_id: int,
    current_user: dict = Depends(get_current_user)
):
    with engine.connect() as connection:

        # 1. Get order details
        order = connection.execute(
            text("""
                SELECT
                    order_id,
                    user_id,
                    restaurant_id,
                    address_id,
                    delivery_address_snapshot,
                    total_amount,
                    order_status,
                    created_at
                FROM orders
                WHERE order_id = :order_id
                  AND user_id = :user_id
            """),
            {
                "order_id": order_id,
                "user_id": current_user["user_id"]
            }
        ).mappings().first()

        if not order:
            raise HTTPException(
                status_code=404,
                detail="Order not found"
            )

        # 2. Get ordered items
        items = connection.execute(
            text("""
                SELECT
                    dish_id,
                    dish_name,
                    quantity,
                    unit_price
                FROM order_items
                WHERE order_id = :order_id
            """),
            {"order_id": order_id}
        ).mappings().all()

        # 3. Get order status history
        history = connection.execute(
            text("""
                SELECT status, changed_at
                FROM order_status_history
                WHERE order_id = :order_id
                ORDER BY changed_at ASC, history_id ASC
            """),
            {"order_id": order_id}
        ).mappings().all()

        return {
            "order_id": order["order_id"],
            "restaurant_id": order["restaurant_id"],
            "order_status": order["order_status"],
            "total_amount": float(order["total_amount"]),
            "delivery_address": json.loads(
                order["delivery_address_snapshot"]
            ),
            "items": [
                {
                    "dish_id": item["dish_id"],
                    "dish_name": item["dish_name"],
                    "quantity": item["quantity"],
                    "unit_price": float(item["unit_price"])
                }
                for item in items
            ],
            "status_history": [
                {
                    "status": entry["status"],
                    "changed_at": str(entry["changed_at"])
                }
                for entry in history
            ]
        }


@app.post("/api/orders/{order_id}/simulate-status")
def simulate_order_status(
    order_id: int,
    request: OrderStatusUpdateRequest,
    current_user: dict = Depends(get_current_user)
):
    allowed_transitions = {
        "PLACED": "ACCEPTED",
        "ACCEPTED": "PREPARING",
        "PREPARING": "OUT_FOR_DELIVERY",
        "OUT_FOR_DELIVERY": "DELIVERED"
    }

    with engine.begin() as connection:

        # 1. Get the user's order
        order = connection.execute(
            text("""
                SELECT order_id, order_status
                FROM orders
                WHERE order_id = :order_id
                AND user_id = :user_id
                FOR UPDATE
            """),
            {
                "order_id": order_id,
                "user_id": current_user["user_id"]
            }
        ).mappings().first()

        if not order:
            raise HTTPException(
                status_code=404,
                detail="Order not found"
            )

        current_status = order["order_status"]
        expected_status = allowed_transitions.get(current_status)

        # 2. Validate the next status
        if expected_status != request.next_status:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid transition. Current status is {current_status}. Expected next status: {expected_status}"
            )

        # 3. Update order status
        connection.execute(
            text("""
                UPDATE orders
                SET order_status = :next_status
                WHERE order_id = :order_id
            """),
            {
                "next_status": request.next_status,
                "order_id": order_id
            }
        )

        # 4. Save status history
        connection.execute(
            text("""
                INSERT INTO order_status_history (
                    order_id,
                    status
                )
                VALUES (
                    :order_id,
                    :next_status
                )
            """),
            {
                "order_id": order_id,
                "next_status": request.next_status
            }
        )

        return {
            "message": "Order status updated successfully",
            "order_id": order_id,
            "previous_status": current_status,
            "current_status": request.next_status
        }


@app.post("/api/orders/{order_id}/cancel")
def cancel_order(
    order_id: int,
    current_user: dict = Depends(get_current_user)
):
    with engine.begin() as connection:

        # 1. Find the user's order
        order = connection.execute(
            text("""
                SELECT order_id, order_status
                FROM orders
                WHERE order_id = :order_id
                AND user_id = :user_id
                FOR UPDATE
            """),
            {
                "order_id": order_id,
                "user_id": current_user["user_id"]
            }
        ).mappings().first()

        if not order:
            raise HTTPException(
                status_code=404,
                detail="Order not found"
            )

        current_status = order["order_status"]

        # 2. Check cancellation eligibility
        if current_status not in [
            "PLACED",
            "ACCEPTED",
            "PREPARING"
        ]:
            raise HTTPException(
                status_code=400,
                detail=f"Order cannot be cancelled because its status is {current_status}"
            )

        # 3. Update order status
        connection.execute(
            text("""
                UPDATE orders
                SET order_status = 'CANCELLED'
                WHERE order_id = :order_id
            """),
            {"order_id": order_id}
        )

        # 4. Record cancellation history
        connection.execute(
            text("""
                INSERT INTO order_status_history (
                    order_id,
                    status
                )
                VALUES (
                    :order_id,
                    'CANCELLED'
                )
            """),
            {"order_id": order_id}
        )

        return {
            "message": "Order cancelled successfully",
            "order_id": order_id,
            "previous_status": current_status,
            "current_status": "CANCELLED"
        }


# AI Chat API
@app.post("/api/ai/chat")
def ai_chat(
    request: AIChatRequest,
    http_request: Request,
    user: dict = Depends(get_current_user)
):
    try:
        auth_header = http_request.headers.get("Authorization", "")
        access_token = auth_header.replace("Bearer ", "", 1).strip()

        ai_response = generate_ai_response(
            request.message,
            access_token
        )

        return {
            "status": "success",
            "user_message": request.message,
            "response": ai_response
        }

    except RuntimeError as error:
        raise HTTPException(
            status_code=503,
            detail=str(error)
        )

# AI Food Recommendations from MySQL

# AI Food Recommendations from MySQL
@app.post("/api/ai/recommendations")
def ai_food_recommendations(
    request: FoodRecommendationRequest,
    user: dict = Depends(get_current_user)
):
    message = request.message.lower()

    # 1. Detect budget
    budget_match = re.search(
        r"(?:under|below|less than|within|budget of)\s*(?:₹|rs\.?|rupees)?\s*(\d+)",
        message
    )

    max_price = (
        request.max_price
        if request.max_price is not None
        else int(budget_match.group(1))
        if budget_match
        else user.get("budget", 300)
    )

    # 2. Detect spice preference
    if re.search(r"\b(mild|not spicy|less spicy|low spice)\b", message):
        message_min_spice, message_max_spice = 1, 2
    elif re.search(r"\bmedium spicy\b", message):
        message_min_spice, message_max_spice = 3, 3
    elif re.search(r"\b(spicy|very spicy|hot)\b", message):
        message_min_spice, message_max_spice = 4, 5
    else:
        message_min_spice, message_max_spice = 1, 5

    min_spice = (
        request.min_spice_level
        if request.min_spice_level is not None
        else message_min_spice
    )

    max_spice = (
        request.max_spice_level
        if request.max_spice_level is not None
        else message_max_spice
    )

    # 3. Detect allergens mentioned in the message
    allergen_keywords = {
        "dairy": ["dairy", "milk", "cheese", "butter", "cream"],
        "egg": ["egg", "eggs"],
        "gluten": ["gluten", "wheat"],
        "peanut": ["peanut", "peanuts", "groundnut", "groundnuts"],
        "shellfish": ["shellfish", "prawn", "prawns", "shrimp", "crab"],
        "soy": ["soy", "soya"],
        "tree_nut": [
            "tree nut", "tree nuts", "almond",
            "cashew", "walnut", "pistachio"
        ]
    }

    requested_allergens = []

    for allergen, keywords in allergen_keywords.items():
        for keyword in keywords:
            if re.search(r"\b" + re.escape(keyword) + r"\b", message):
                requested_allergens.append(allergen)
                break

    requested_allergens = list(set(requested_allergens))

    # 4. Detect diet preference
    if re.search(r"\b(non[- ]?veg|nonvegetarian)\b", message):
        diet = "nonveg"
    elif re.search(r"\bjain\b", message):
        diet = "jain"
    elif re.search(r"\b(eggetarian|eggitarian)\b", message):
        diet = "eggetarian"
    elif re.search(r"\b(vegetarian|veg)\b", message):
        diet = "veg"
    else:
        diet = user["diet"]

    # 5. Detect requested dish keyword
    dish_keyword_match = re.search(
        r"\b(biryani|pizza|dosa|idli|burger|sandwich|pasta|"
        r"noodles|pulao|paratha|upma|khichdi|fried rice)\b",
        message
    )

    dish_keyword = (
        dish_keyword_match.group(1)
        if dish_keyword_match
        else None
    )

    # 6. Build MySQL query
    query = """
        SELECT
            d.dish_id,
            d.dish_name,
            d.description,
            d.food_type,
            d.spice_level,
            d.price,
            d.rating,
            d.prep_time,
            r.restaurant_id,
            r.restaurant_name,
            r.city
        FROM dishes d
        JOIN restaurants r
            ON d.restaurant_id = r.restaurant_id
        WHERE d.is_available = 1
          AND r.is_open = 1
          AND r.city = :city
          AND d.price <= :max_price
          AND d.spice_level BETWEEN :min_spice AND :max_spice

          AND NOT EXISTS (
              SELECT 1
              FROM dish_allergens da
              JOIN user_allergens ua
                  ON da.allergen_id = ua.allergen_id
              WHERE da.dish_id = d.dish_id
                AND ua.user_id = :user_id
          )
    """

    # 7. Exclude allergens requested in chat
    allergen_params = {}

    if requested_allergens:
        placeholders = []

        for index, allergen in enumerate(requested_allergens):
            param_name = f"allergen_{index}"
            placeholders.append(f":{param_name}")
            allergen_params[param_name] = allergen

        query += f"""
            AND NOT EXISTS (
                SELECT 1
                FROM dish_allergens da
                JOIN allergens a
                    ON da.allergen_id = a.allergen_id
                WHERE da.dish_id = d.dish_id
                  AND a.allergen_name IN ({", ".join(placeholders)})
            )
        """

    # 8. Apply dietary filters
    if diet == "veg":
        query += " AND d.food_type = 'veg'"

    elif diet == "eggetarian":
        query += " AND d.food_type IN ('veg', 'egg')"

    elif diet == "jain":
        query += """
            AND d.food_type = 'veg'
            AND d.is_jain_friendly = 1
        """

    elif diet == "nonveg":
        query += " AND d.food_type IN ('veg', 'egg', 'nonveg')"

    # 9. Filter by requested dish name
    if dish_keyword:
        query += " AND d.dish_name LIKE :dish_keyword"

    # 10. Sort by rating
    query += " ORDER BY d.rating DESC LIMIT 20"

    # 11. Prepare SQL parameters
    params = {
        "city": user["city"],
        "max_price": max_price,
        "min_spice": min_spice,
        "max_spice": max_spice,
        "user_id": user["user_id"]
    }

    params.update(allergen_params)

    if dish_keyword:
        params["dish_keyword"] = f"%{dish_keyword}%"

    # 12. Execute query
    with engine.connect() as connection:
        result = connection.execute(
            text(query),
            params
        ).mappings().all()

    recommendations = [dict(row) for row in result]

    return {
        "status": "success",
        "count": len(recommendations),
        "recommendations": recommendations
    }
