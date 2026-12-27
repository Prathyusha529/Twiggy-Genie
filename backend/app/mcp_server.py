from mcp.server.fastmcp import FastMCP

from mcp.server.auth.middleware.auth_context import get_access_token

from app.auth import verify_access_token
from app.database import engine
from sqlalchemy import text

from pydantic import AnyHttpUrl
from mcp.server.auth.settings import AuthSettings

from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.auth.settings import AuthSettings


class TwiggyTokenVerifier(TokenVerifier):

    async def verify_token(self, token: str) -> AccessToken | None:

        payload = verify_access_token(token)

        if not payload:
            return None

        return AccessToken(
            token=token,
            client_id="twiggy-genie",
            scopes=["user"],
            expires_at=payload["exp"],
            subject=str(payload["sub"]),
            claims=payload
        )

# Create MCP server
mcp = FastMCP(
    "Twiggy Genie",
    host="0.0.0.0",
    port=8001,
    token_verifier=TwiggyTokenVerifier(),
    auth=AuthSettings(
        issuer_url=AnyHttpUrl("http://127.0.0.1:8000"),
        resource_server_url=AnyHttpUrl("http://127.0.0.1:8001/mcp"),
        required_scopes=["user"],
        validate_token_resource=False
    )
)

def get_mcp_user():

    access_token = get_access_token()

    if not access_token:
        raise ValueError("Authentication required")

    user_id = int(access_token.subject)

    with engine.connect() as connection:

        user = connection.execute(
            text("""
                SELECT user_id, diet, city, default_budget
                FROM users
                WHERE user_id = :user_id
            """),
            {"user_id": user_id}
        ).mappings().first()

        if not user:
            raise ValueError("User not found")

        return dict(user)

@mcp.tool()
def search_restaurants(
    cuisine: str | None = None,
    open_only: bool = True,
    min_rating: float | None = None
):
    """
    Search restaurants based on cuisine, availability and rating.
    """

    user = get_mcp_user()

    query = """
        SELECT
            restaurant_id,
            restaurant_name,
            description,
            cuisine,
            city,
            rating,
            is_open,
            price_band
        FROM restaurants
        WHERE city = :city
    """

    params = {
        "city": user["city"]
    }

    if cuisine:
        query += " AND cuisine = :cuisine"
        params["cuisine"] = cuisine

    if open_only:
        query += " AND is_open = 1"

    if min_rating is not None:
        query += " AND rating >= :min_rating"
        params["min_rating"] = min_rating

    query += " ORDER BY rating DESC LIMIT 20"

    with engine.connect() as connection:
        restaurants = connection.execute(
            text(query),
            params
        ).mappings().all()

    return {
        "count": len(restaurants),
        "restaurants": [dict(r) for r in restaurants]
    }



@mcp.tool()
def get_menu(
    restaurant_id: int,
    max_price: float = None,
    min_rating: float = 0,
    jain_only: bool = False
):
    """
    Get available restaurant dishes while respecting the user's
    dietary preference and allergen restrictions.
    """

    user = get_mcp_user()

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
        JOIN restaurants r
            ON d.restaurant_id = r.restaurant_id
        WHERE d.restaurant_id = :restaurant_id
          AND d.is_available = 1
          AND r.is_open = 1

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
        "restaurant_id": restaurant_id,
        "count": len(result),
        "menu": [dict(row) for row in result]
    }



@mcp.tool()
def add_to_cart(dish_id: int, quantity: int = 1):
    """
    Add a dish to the authenticated user's active cart.
    Enforces dietary, allergen, availability and quantity restrictions.
    """

    user = get_mcp_user()
    user_id = user["user_id"]

    if quantity < 1 or quantity > 20:
        raise ValueError("Quantity must be between 1 and 20")

    with engine.begin() as connection:

        # 1. Check dish and restaurant availability
        dish = connection.execute(
            text("""
                SELECT
                    d.dish_id,
                    d.food_type,
                    d.is_jain_friendly,
                    d.price,
                    d.is_available,
                    d.restaurant_id,
                    r.is_open
                FROM dishes d
                JOIN restaurants r
                    ON d.restaurant_id = r.restaurant_id
                WHERE d.dish_id = :dish_id
            """),
            {"dish_id": dish_id}
        ).mappings().first()

        if dish is None:
            raise ValueError("Dish not found")

        if not dish["is_available"]:
            raise ValueError("Dish is not available")

        if not dish["is_open"]:
            raise ValueError("Restaurant is currently closed")

        # 2. Check dietary preference
        diet = user["diet"]
        food_type = dish["food_type"]

        if diet == "veg" and food_type != "veg":
            raise ValueError("This dish does not match your vegetarian diet")

        if diet == "eggetarian" and food_type == "nonveg":
            raise ValueError("Non-vegetarian dishes are not allowed")

        if diet == "jain" and (
            food_type != "veg" or not dish["is_jain_friendly"]
        ):
            raise ValueError("This dish does not match your Jain diet")

        # 3. Check allergens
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
                "dish_id": dish_id,
                "user_id": user_id
            }
        ).scalar()

        if allergen_match > 0:
            raise ValueError(
                "Dish contains an allergen from your profile"
            )

        # 4. Find active cart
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
            raise ValueError(
                "Your active cart belongs to another restaurant. "
                "Please clear or checkout that cart first."
            )

        # 5. Create cart if necessary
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
                "dish_id": dish_id
            }
        ).mappings().first()

        if existing_item:
            new_quantity = existing_item["quantity"] + quantity

            if new_quantity > 20:
                raise ValueError("Maximum quantity allowed is 20")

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
                    "dish_id": dish_id,
                    "quantity": quantity,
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
        "dish_id": dish_id,
        "quantity_added": quantity
    }



@mcp.tool()
def view_cart():
    """
    View the authenticated user's active shopping cart.
    """

    user = get_mcp_user()
    user_id = user["user_id"]

    with engine.connect() as connection:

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
            float(item["total_price"]) for item in items
        )

    return {
        "cart_id": cart["cart_id"],
        "restaurant_id": cart["restaurant_id"],
        "restaurant_name": cart["restaurant_name"],
        "cart_status": cart["cart_status"],
        "items": [dict(item) for item in items],
        "subtotal": round(subtotal, 2)
    }


@mcp.tool()
def preview_order(address_id: int):
    """
    Preview the order and generate a confirmation ID.
    The user must review the preview before placing an order.
    """

    import hashlib
    import uuid
    from datetime import datetime, timedelta, timezone

    user = get_mcp_user()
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
                "address_id": address_id,
                "user_id": user_id
            }
        ).mappings().first()

        if address is None:
            raise ValueError("Delivery address not found")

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
            raise ValueError("Your cart is empty")

        # 3. Get cart items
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
                WHERE ci.cart_id = :cart_id
                ORDER BY ci.dish_id
            """),
            {"cart_id": cart["cart_id"]}
        ).mappings().all()

        if not items:
            raise ValueError("Your cart has no items")

        if not items[0]["is_open"]:
            raise ValueError("Restaurant is currently closed")

        subtotal = 0
        item_details = []

        for item in items:

            if not item["is_available"]:
                raise ValueError(f"{item['dish_name']} is unavailable")

            # 4. Validate diet
            if user["diet"] == "veg" and item["food_type"] != "veg":
                raise ValueError("Cart contains a non-vegetarian dish")

            if user["diet"] == "eggetarian" and item["food_type"] == "nonveg":
                raise ValueError("Cart contains a non-vegetarian dish")

            if user["diet"] == "jain" and (
                item["food_type"] != "veg"
                or not item["is_jain_friendly"]
            ):
                raise ValueError("Cart contains a dish that does not match your Jain diet")

            # 5. Validate allergens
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
                raise ValueError(
                    f"{item['dish_name']} contains an allergen from your profile"
                )

            line_total = float(item["price"]) * item["quantity"]
            subtotal += line_total

            item_details.append({
                "dish_id": item["dish_id"],
                "dish_name": item["dish_name"],
                "quantity": item["quantity"],
                "unit_price": float(item["price"]),
                "total_price": line_total
            })

        # 6. Calculate total and budget
        delivery_charge = 0
        total_amount = subtotal + delivery_charge
        user_budget = float(user["default_budget"])
        budget_exceeded = total_amount > user_budget

        # 7. Generate cart snapshot hash
        snapshot_data = "|".join(
            f"{item['dish_id']}:{item['quantity']}:{item['price']}"
            for item in items
        )

        cart_snapshot_hash = hashlib.sha256(
            snapshot_data.encode()
        ).hexdigest()

        # 8. Generate confirmation ID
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
                "address_id": address_id,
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


@mcp.tool()
def place_order(
    confirmation_id: str,
    budget_confirmation: bool = False,
    extra_confirmation: bool = False
):
    """
    Place an order only after the user explicitly confirms the order preview.
    """
    import hashlib
    import json
    from datetime import datetime

    user = get_mcp_user()
    user_id = user["user_id"]

    with engine.begin() as connection:

        # 1. Validate confirmation
        confirmation = connection.execute(
            text("""
                SELECT confirmation_id, cart_id, cart_snapshot_hash,
                       expires_at, used_at, address_id
                FROM order_confirmations
                WHERE confirmation_id = :confirmation_id
                  AND user_id = :user_id
                FOR UPDATE
            """),
            {
                "confirmation_id": confirmation_id,
                "user_id": user_id
            }
        ).mappings().first()

        if confirmation is None:
            raise ValueError("Invalid confirmation ID")

        if confirmation["used_at"] is not None:
            raise ValueError("This confirmation ID has already been used")

        if confirmation["expires_at"] < datetime.utcnow():
            raise ValueError("Confirmation ID has expired. Please preview your order again.")

        # 2. Get active cart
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
            raise ValueError("Active cart not found")

        # 3. Get cart items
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
                JOIN restaurants r ON d.restaurant_id = r.restaurant_id
                WHERE ci.cart_id = :cart_id
                ORDER BY ci.dish_id
            """),
            {"cart_id": cart["cart_id"]}
        ).mappings().all()

        if not items:
            raise ValueError("Your cart is empty")

        if not items[0]["is_open"]:
            raise ValueError("Restaurant is currently closed")

        # 4. Validate items and calculate total
        subtotal = 0
        item_details = []
        snapshot_data = []

        for item in items:

            if not item["is_available"]:
                raise ValueError(f"{item['dish_name']} is unavailable")

            if user["diet"] == "veg" and item["food_type"] != "veg":
                raise ValueError("Cart contains a non-vegetarian dish")

            if user["diet"] == "eggetarian" and item["food_type"] == "nonveg":
                raise ValueError("Cart contains a non-vegetarian dish")

            if user["diet"] == "jain" and (
                item["food_type"] != "veg" or not item["is_jain_friendly"]
            ):
                raise ValueError("Cart contains a dish that does not match your Jain diet")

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
                raise ValueError(
                    f"{item['dish_name']} contains an allergen from your profile"
                )

            line_total = float(item["price"]) * item["quantity"]
            subtotal += line_total

            item_details.append({
                "dish_id": item["dish_id"],
                "dish_name": item["dish_name"],
                "quantity": item["quantity"],
                "unit_price": float(item["price"]),
                "total_price": line_total
            })

            snapshot_data.append(
                f"{item['dish_id']}:{item['quantity']}:{item['price']}"
            )

        # 5. Verify cart has not changed since preview
        cart_snapshot_hash = hashlib.sha256(
            "|".join(snapshot_data).encode()
        ).hexdigest()

        if cart_snapshot_hash != confirmation["cart_snapshot_hash"]:
            raise ValueError(
                "Cart changed after preview. Please generate a new order preview."
            )

        # 6. Check budget and extra confirmation
        delivery_charge = 0
        total_amount = subtotal + delivery_charge
        user_budget = float(user["default_budget"])

        if total_amount > user_budget and not budget_confirmation:
            raise ValueError(
                "Order exceeds your budget. Explicit budget confirmation is required."
            )

        if total_amount > 2000 and not extra_confirmation:
            raise ValueError(
                "Order exceeds ₹2,000. Additional confirmation is required."
            )

        # 7. Get delivery address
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
            raise ValueError("Delivery address not found")

        address_snapshot = json.dumps(dict(address))

        # 8. Create order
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
                "address_id": confirmation["address_id"],
                "delivery_address_snapshot": address_snapshot,
                "total_amount": total_amount
            }
        )

        order_id = order_result.lastrowid

        # 9. Insert order items
        for item in item_details:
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
                    "unit_price": item["unit_price"]
                }
            )

        # 10. Record initial order status
        connection.execute(
            text("""
                INSERT INTO order_status_history (order_id, status)
                VALUES (:order_id, 'PLACED')
            """),
            {"order_id": order_id}
        )

        # 11. Mark confirmation as used
        connection.execute(
            text("""
                UPDATE order_confirmations
                SET used_at = CURRENT_TIMESTAMP
                WHERE confirmation_id = :confirmation_id
            """),
            {"confirmation_id": confirmation_id}
        )

        # 12. Close the cart
        connection.execute(
            text("""
                UPDATE carts
                SET cart_status = 'checked_out'
                WHERE cart_id = :cart_id
            """),
            {"cart_id": cart["cart_id"]}
        )

    return {
        "message": "Order placed successfully",
        "order_id": order_id,
        "order_status": "PLACED",
        "restaurant_id": cart["restaurant_id"],
        "delivery_address": dict(address),
        "items": item_details,
        "subtotal": round(subtotal, 2),
        "delivery_charge": delivery_charge,
        "total_amount": round(total_amount, 2)
    }


@mcp.tool()
def track_order(order_id: int):
    """
    Track an order and retrieve its items and status history.
    """
    user = get_mcp_user()
    user_id = user["user_id"]

    with engine.connect() as connection:

        order = connection.execute(
            text("""
                SELECT
                    o.order_id,
                    o.restaurant_id,
                    r.restaurant_name,
                    o.total_amount,
                    o.order_status,
                    o.created_at,
                    o.delivery_address_snapshot
                FROM orders o
                JOIN restaurants r
                    ON o.restaurant_id = r.restaurant_id
                WHERE o.order_id = :order_id
                  AND o.user_id = :user_id
            """),
            {
                "order_id": order_id,
                "user_id": user_id
            }
        ).mappings().first()

        if order is None:
            raise ValueError("Order not found")

        items = connection.execute(
            text("""
                SELECT
                    dish_id,
                    dish_name,
                    quantity,
                    unit_price,
                    quantity * unit_price AS total_price
                FROM order_items
                WHERE order_id = :order_id
            """),
            {"order_id": order_id}
        ).mappings().all()

        history = connection.execute(
            text("""
                SELECT status, changed_at
                FROM order_status_history
                WHERE order_id = :order_id
                ORDER BY changed_at ASC
            """),
            {"order_id": order_id}
        ).mappings().all()

    return {
        "order": dict(order),
        "items": [dict(item) for item in items],
        "status_history": [dict(record) for record in history]
    }



@mcp.tool()
def cancel_order(order_id: int):
    """
    Cancel an order if it has not yet been dispatched.
    Only PLACED, ACCEPTED, and PREPARING orders can be cancelled.
    """
    user = get_mcp_user()
    user_id = user["user_id"]

    with engine.begin() as connection:

        # Find the order belonging to the logged-in user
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
                "user_id": user_id
            }
        ).mappings().first()

        if order is None:
            raise ValueError("Order not found")

        # Check whether cancellation is allowed
        allowed_statuses = ["PLACED", "ACCEPTED", "PREPARING"]

        if order["order_status"] not in allowed_statuses:
            raise ValueError(
                f"Order cannot be cancelled because its current status is {order['order_status']}"
            )

        # Update order status
        connection.execute(
            text("""
                UPDATE orders
                SET order_status = 'CANCELLED'
                WHERE order_id = :order_id
                  AND user_id = :user_id
            """),
            {
                "order_id": order_id,
                "user_id": user_id
            }
        )

        # Record cancellation in status history
        connection.execute(
            text("""
                INSERT INTO order_status_history (order_id, status)
                VALUES (:order_id, 'CANCELLED')
            """),
            {"order_id": order_id}
        )

    return {
        "message": "Order cancelled successfully",
        "order_id": order_id,
        "previous_status": order["order_status"],
        "current_status": "CANCELLED"
    }


if __name__ == "__main__":
    mcp.run(transport="streamable-http")

