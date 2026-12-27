
import { useEffect, useState } from "react";

import {
  getRestaurants,
  getRestaurantMenu,
  addToCartAPI,
  getCartAPI,
  updateCartAPI,
  removeCartItemAPI,
  previewOrderAPI,
  placeOrderAPI,
  trackOrderAPI,
  simulateOrderStatusAPI,
  sendAIChat,
  getAIRecommendations,
} from "./api";

import {
  Send,
  ShoppingCart,
  Sparkles,
  Utensils,
  Plus,
  Minus,
  Bot,
  User,
} from "lucide-react";

import "./App.css";

function App() {
  const [message, setMessage] = useState("");

  const [messages, setMessages] = useState([
    {
      role: "assistant",
      content:
        "Hello! I'm Twiggy Genie. Tell me what food you're craving, and I'll help you find the perfect meal.",
    },
  ]);

  const [aiLoading, setAiLoading] = useState(false);

  const [cartItems, setCartItems] = useState([]);

  const [orderPreview, setOrderPreview] = useState(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState("");

  const [budgetConfirmed, setBudgetConfirmed] = useState(false);
  const [extraConfirmed, setExtraConfirmed] = useState(false);
  const [placingOrder, setPlacingOrder] = useState(false);

  const [orderId, setOrderId] = useState("3");
  const [trackedOrder, setTrackedOrder] = useState(null);
  const [trackingError, setTrackingError] = useState("");
  const [trackingLoading, setTrackingLoading] = useState(false);

  const [simulatingStatus, setSimulatingStatus] = useState(false);
  const [simulationError, setSimulationError] = useState("");

  const [cartLoading, setCartLoading] = useState(false);
  const [cartError, setCartError] = useState("");

  const [restaurants, setRestaurants] = useState([]);
  const [loadingRestaurants, setLoadingRestaurants] = useState(true);
  const [restaurantError, setRestaurantError] = useState("");

  const [selectedRestaurant, setSelectedRestaurant] = useState(null);
  const [menuItems, setMenuItems] = useState([]);
  const [loadingMenu, setLoadingMenu] = useState(false);
  const [menuError, setMenuError] = useState("");

  // Load restaurants
  useEffect(() => {
    getRestaurants()
      .then((data) => {
        setRestaurants(data.restaurants || data);
      })
      .catch((error) => {
        setRestaurantError(error.message);
      })
      .finally(() => {
        setLoadingRestaurants(false);
      });
  }, []);

  // Load cart
  useEffect(() => {
    loadCart();
  }, []);

  // Preview order
  async function handlePreviewOrder() {
    setPreviewLoading(true);
    setPreviewError("");
    setOrderPreview(null);

    try {
      const data = await previewOrderAPI(3);

      console.log("ORDER PREVIEW:", data);

      setOrderPreview(data);
    } catch (error) {
      console.error("Order preview error:", error);
      setPreviewError(error.message);
    } finally {
      setPreviewLoading(false);
    }
  }

  // Place order
  async function handlePlaceOrder() {
    if (!orderPreview) return;

    if (orderPreview.budget_exceeded && !budgetConfirmed) {
      setPreviewError(
        "Please confirm that you accept exceeding your budget."
      );
      return;
    }

    if (
      orderPreview.requires_extra_confirmation &&
      !extraConfirmed
    ) {
      setPreviewError(
        "Please provide additional confirmation for orders above ₹2,000."
      );
      return;
    }

    setPlacingOrder(true);
    setPreviewError("");

    try {
      const data = await placeOrderAPI(
        orderPreview.confirmation_id,
        budgetConfirmed,
        extraConfirmed
      );

      console.log("ORDER PLACED:", data);
      alert("Order placed successfully!");

      setOrderPreview(null);
      setBudgetConfirmed(false);
      setExtraConfirmed(false);

      await loadCart();
    } catch (error) {
      console.error("Place order error:", error);
      setPreviewError(error.message);
    } finally {
      setPlacingOrder(false);
    }
  }

  // Track order
  async function handleTrackOrder() {
    if (!orderId.trim()) {
      setTrackingError("Please enter an order ID.");
      return;
    }

    setTrackingLoading(true);
    setTrackingError("");
    setTrackedOrder(null);

    try {
      const data = await trackOrderAPI(orderId);

      console.log("TRACKED ORDER:", data);

      setTrackedOrder(data);
    } catch (error) {
      console.error("Order tracking error:", error);
      setTrackingError(error.message);
    } finally {
      setTrackingLoading(false);
    }
  }

  // Simulate order status
  async function handleSimulateStatus(nextStatus) {
    setSimulatingStatus(true);
    setSimulationError("");

    try {
      await simulateOrderStatusAPI(orderId, nextStatus);

      const updatedOrder = await trackOrderAPI(orderId);

      setTrackedOrder(updatedOrder);
    } catch (error) {
      setSimulationError(error.message);
    } finally {
      setSimulatingStatus(false);
    }
  }

  // Load backend cart
  async function loadCart() {
    setCartLoading(true);
    setCartError("");

    try {
      const data = await getCartAPI();

      console.log("BACKEND CART:", data);

      setCartItems(
        (data.items || []).map((item) => ({
          cart_item_id: item.cart_item_id,
          dish_id: item.dish_id,
          name: item.dish_name,
          price: Number(item.unit_price),
          quantity: item.quantity,
        }))
      );
    } catch (error) {
      console.error("Cart loading error:", error);
      setCartError(error.message);
    } finally {
      setCartLoading(false);
    }
  }

  // Load selected restaurant menu
  async function handleRestaurantSelect(restaurant) {
    setSelectedRestaurant(restaurant);
    setMenuItems([]);
    setMenuError("");
    setLoadingMenu(true);

    try {
      const data = await getRestaurantMenu(
        restaurant.restaurant_id
      );

      console.log("MENU API RESPONSE:", data);

      if (Array.isArray(data.menu)) {
        setMenuItems(data.menu);
      } else {
        setMenuItems([]);
        setMenuError("Menu data format is incorrect.");
      }
    } catch (error) {
      console.error("Menu loading error:", error);
      setMenuError(error.message);
    } finally {
      setLoadingMenu(false);
    }
  }

  // Add dish to backend cart
  async function addToCart(dish) {
    try {
      await addToCartAPI(dish.dish_id, 1);

      await loadCart();

      console.log("Dish added to backend cart:", dish.dish_name);
    } catch (error) {
      console.error("Add to cart error:", error);
      alert(error.message);
    }
  }

  // Update cart quantity
  async function updateQuantity(
    cartItemId,
    currentQuantity,
    change
  ) {
    const newQuantity = currentQuantity + change;

    try {
      if (newQuantity <= 0) {
        await removeCartItemAPI(cartItemId);
      } else {
        await updateCartAPI(cartItemId, newQuantity);
      }

      await loadCart();
    } catch (error) {
      console.error("Cart update error:", error);
      alert(error.message);
    }
  }

  // AI Chat Integration with Ollama
  async function sendMessage() {
    const userMessage = message.trim();

    if (!userMessage || aiLoading) return;

    setMessages((previous) => [
      ...previous,
      { role: "user", content: userMessage },
    ]);

    setMessage("");
    setAiLoading(true);

    try {
      const isMenuOrRestaurantRequest =
        /(menu|restaurant|hotel|show me.*dishes|dishes.*from)/i.test(
          userMessage
        );

      const isFoodRequest =
        !isMenuOrRestaurantRequest &&
        /(recommend|suggest|food|dish|spicy|biryani|pizza|dosa|meal)/i.test(
          userMessage
        );


      if (isFoodRequest) {
        const budgetMatch = userMessage.match(
          /(?:under|below|less than|within|budget of)\s*(?:₹|rs\.?|rupees?)?\s*(\d+)/i
        );

        const maxPrice = budgetMatch
          ? Number(budgetMatch[1])
          : undefined;

        const data = await getAIRecommendations(
          userMessage,
          maxPrice
        );

        setMessages((previous) => [
          ...previous,
          {
            role: "assistant",
            content:
              data.count > 0
                ? `I found ${data.count} matching dishes for you:`
                : "Sorry, I couldn't find matching dishes. Try changing your budget or preferences.",
            recommendations: data.recommendations,
          },
        ]);
      } else {
        const data = await sendAIChat(userMessage);

        setMessages((previous) => [
          ...previous,
          {
            role: "assistant",
            content: data.response,
          },
        ]);
      }
    } catch (error) {
      console.error("AI Error:", error);

      setMessages((previous) => [
        ...previous,
        {
          role: "assistant",
          content: `Sorry, something went wrong: ${error.message}`,
        },
      ]);
    } finally {
      setAiLoading(false);
    }
  }

  // Calculate cart total
  const total = cartItems.reduce(
    (sum, item) => sum + item.price * item.quantity,
    0
  );

  return (
    <div className="app">
      {/* Header */}
      <header className="navbar">
        <div className="brand">
          <div className="brand-icon">
            <Utensils size={22} />
          </div>

          <div>
            <h2>Twiggy Genie</h2>
            <span>Your AI Food Assistant</span>
          </div>
        </div>

        <div className="header-status">
          <span className="status-dot"></span>
          Assistant Online
        </div>
      </header>

      <main className="main-layout">
        <section className="chat-section">
          {/* Welcome */}
          <div className="welcome">
            <div className="welcome-icon">
              <Sparkles size={28} />
            </div>

            <h1>What are you craving today?</h1>

            <p>
              Tell me your food preferences, budget, and delivery
              requirements.
            </p>
          </div>

          {/* Restaurants */}
          <div className="restaurant-results">
            <h2>Available Restaurants</h2>

            {loadingRestaurants && (
              <p>Loading restaurants...</p>
            )}

            {restaurantError && (
              <p className="error-message">{restaurantError}</p>
            )}

            {!loadingRestaurants &&
              !restaurantError &&
              restaurants.length === 0 && (
                <p>No restaurants found.</p>
              )}

            {restaurants.map((restaurant) => (
              <div
                className={`restaurant-card ${
                  selectedRestaurant?.restaurant_id ===
                  restaurant.restaurant_id
                    ? "selected-restaurant"
                    : ""
                }`}
                key={restaurant.restaurant_id}
                onClick={() => handleRestaurantSelect(restaurant)}
                role="button"
                tabIndex={0}
                onKeyDown={(event) => {
                  if (event.key === "Enter") {
                    handleRestaurantSelect(restaurant);
                  }
                }}
              >
                <div className="restaurant-info">
                  <h3>{restaurant.restaurant_name}</h3>
                  <p>{restaurant.cuisine || "Various cuisines"}</p>
                  <p>⭐ {restaurant.rating}</p>
                </div>

                <span className="restaurant-city">
                  {restaurant.city}
                </span>
              </div>
            ))}

            {/* Restaurant Menu */}
            {selectedRestaurant && (
              <div className="menu-section">
                <h2>
                  {selectedRestaurant.restaurant_name} - Menu
                </h2>

                {loadingMenu && <p>Loading menu...</p>}

                {menuError && (
                  <p className="error-message">{menuError}</p>
                )}

                {!loadingMenu &&
                  !menuError &&
                  menuItems.length === 0 && (
                    <p>No menu items found.</p>
                  )}

                {!loadingMenu &&
                  menuItems.map((dish) => (
                    <div
                      className="menu-item"
                      key={dish.dish_id}
                    >
                      <div className="menu-item-info">
                        <h3>{dish.dish_name}</h3>
                        <p>
                          ₹{Number(dish.price).toFixed(2)}
                        </p>
                      </div>

                      <button
                        className="add-cart-button"
                        onClick={() => addToCart(dish)}
                      >
                        <Plus size={16} />
                        Add
                      </button>
                    </div>
                  ))}
              </div>
            )}
          </div>

          {/* Chat Messages */}
          <div className="messages">
            {messages.map((item, index) => (
              <div
                key={index}
                className={`message ${item.role}`}
              >
                <div className="avatar">
                  {item.role === "assistant" ? (
                    <Bot size={20} />
                  ) : (
                    <User size={20} />
                  )}
                </div>

                <div className="message-content">
                  <strong>
                    {item.role === "assistant" ? "Genie" : "You"}
                  </strong>

                  <p>{item.content}</p>

                  {item.recommendations?.map((dish) => (
                    <div
                      className="recommendation-card"
                      key={dish.dish_id}
                    >
                      <h4>{dish.dish_name}</h4>
                      <p>Restaurant: {dish.restaurant_name}</p>
                      <p>Price: ₹{Number(dish.price).toFixed(2)}</p>
                      <p>Rating: ⭐ {dish.rating ?? "Not rated"}</p>
                      <p>Preparation time: {dish.prep_time} minutes</p>

                      <button
                        className="add-cart-button"
                        onClick={() => addToCart(dish)}
                      >
                        <Plus size={16} />
                        Add to Cart
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            ))}

            {aiLoading && (
              <div className="message assistant">
                <div className="avatar">
                  <Bot size={20} />
                </div>

                <div className="message-content">
                  <strong>Genie</strong>
                  <p>Thinking...</p>
                </div>
              </div>
            )}
          </div>

          {/* Chat Input */}
          <div className="chat-input-area">
            <div className="chat-input">
              <input
                type="text"
                placeholder="Ask Genie for food..."
                value={message}
                disabled={aiLoading}
                onChange={(event) =>
                  setMessage(event.target.value)
                }
                onKeyDown={(event) => {
                  if (event.key === "Enter") sendMessage();
                }}
              />

              <button
                onClick={sendMessage}
                disabled={aiLoading || !message.trim()}
                aria-label="Send message"
              >
                <Send size={20} />
              </button>
            </div>

            <p className="input-hint">
              Genie helps you discover food based on your preferences.
            </p>
          </div>
        </section>

        {/* Cart */}
        <aside className="cart-section">
          <div className="cart-header">
            <div>
              <ShoppingCart size={22} />
              <h2>Your Cart</h2>
            </div>

            <span className="cart-count">
              {cartItems.reduce(
                (sum, item) => sum + item.quantity,
                0
              )}
            </span>
          </div>

          {cartLoading && <p>Loading cart...</p>}
          {cartError && (
            <p className="error-message">{cartError}</p>
          )}

          {cartItems.length === 0 ? (
            <div className="empty-cart">
              <ShoppingCart size={42} />
              <h3>Your cart is empty</h3>
              <p>Your selected dishes will appear here.</p>
            </div>
          ) : (
            <>
              <div className="cart-items">
                {cartItems.map((item) => (
                  <div
                    className="cart-item"
                    key={item.cart_item_id}
                  >
                    <div>
                      <h4>{item.name}</h4>
                      <p>₹{item.price.toFixed(2)}</p>
                    </div>

                    <div className="quantity-controls">
                      <button
                        onClick={() =>
                          updateQuantity(
                            item.cart_item_id,
                            item.quantity,
                            -1
                          )
                        }
                      >
                        <Minus size={14} />
                      </button>

                      <span>{item.quantity}</span>

                      <button
                        onClick={() =>
                          updateQuantity(
                            item.cart_item_id,
                            item.quantity,
                            1
                          )
                        }
                      >
                        <Plus size={14} />
                      </button>
                    </div>
                  </div>
                ))}
              </div>

              <div className="cart-total">
                <span>Total</span>
                <strong>₹{total.toFixed(2)}</strong>
              </div>

              <button
                className="preview-order-button"
                onClick={handlePreviewOrder}
                disabled={previewLoading || cartItems.length === 0}
              >
                {previewLoading
                  ? "Preparing Preview..."
                  : "Preview Order"}
              </button>

              {previewError && (
                <p className="error-message">{previewError}</p>
              )}

              {orderPreview && (
                <div className="order-preview">
                  <h3>Order Summary</h3>

                  <p>
                    Restaurant ID: {orderPreview.restaurant_id}
                  </p>

                  <p>
                    Total Amount: ₹
                    {Number(orderPreview.total_amount).toFixed(2)}
                  </p>

                  <p>
                    Your Budget: ₹{orderPreview.user_budget}
                  </p>

                  {orderPreview.budget_exceeded && (
                    <p className="error-message">
                      {orderPreview.budget_warning}
                    </p>
                  )}

                  {orderPreview.requires_extra_confirmation && (
                    <p className="error-message">
                      {orderPreview.extra_confirmation_message}
                    </p>
                  )}

                  {orderPreview.budget_exceeded && (
                    <label>
                      <input
                        type="checkbox"
                        checked={budgetConfirmed}
                        onChange={(e) =>
                          setBudgetConfirmed(e.target.checked)
                        }
                      />
                      I accept that this order exceeds my ₹500 budget.
                    </label>
                  )}

                  {orderPreview.requires_extra_confirmation && (
                    <label>
                      <input
                        type="checkbox"
                        checked={extraConfirmed}
                        onChange={(e) =>
                          setExtraConfirmed(e.target.checked)
                        }
                      />
                      I give additional confirmation for an order above ₹2,000.
                    </label>
                  )}

                  <button
                    className="preview-order-button"
                    onClick={handlePlaceOrder}
                    disabled={
                      placingOrder ||
                      (orderPreview.budget_exceeded &&
                        !budgetConfirmed) ||
                      (orderPreview.requires_extra_confirmation &&
                        !extraConfirmed)
                    }
                  >
                    {placingOrder
                      ? "Placing Order..."
                      : "Confirm & Place Order"}
                  </button>

                  <p>
                    Delivery Address:
                    {typeof orderPreview.delivery_address === "object"
                      ? JSON.stringify(orderPreview.delivery_address)
                      : orderPreview.delivery_address}
                  </p>

                  <p>
                    Confirmation ID: {orderPreview.confirmation_id}
                  </p>

                  <p>
                    Please review your order before confirming.
                  </p>
                </div>
              )}
            </>
          )}

          <div className="cart-footer">
            <p>
              Orders require your confirmation before placement.
            </p>
          </div>
        </aside>

        {/* Order Tracking */}
        <section className="order-tracking">
          <h2>Track Your Order</h2>

          <input
            type="number"
            placeholder="Enter Order ID"
            value={orderId}
            onChange={(e) => setOrderId(e.target.value)}
          />

          <button
            onClick={handleTrackOrder}
            disabled={trackingLoading}
          >
            {trackingLoading ? "Tracking..." : "Track Order"}
          </button>

          {trackingError && (
            <p className="error-message">{trackingError}</p>
          )}

          {trackedOrder && (
            <div className="tracking-result">
              <h3>Order Details</h3>

              <p>
                <strong>Order ID:</strong> {trackedOrder.order_id}
              </p>

              <p>
                <strong>Status:</strong> {trackedOrder.order_status}
              </p>

              <div className="status-simulator">
                <h4>Development Status Simulator</h4>

                {trackedOrder.order_status === "PLACED" && (
                  <button
                    onClick={() =>
                      handleSimulateStatus("ACCEPTED")
                    }
                    disabled={simulatingStatus}
                  >
                    Mark as Accepted
                  </button>
                )}

                {trackedOrder.order_status === "ACCEPTED" && (
                  <button
                    onClick={() =>
                      handleSimulateStatus("PREPARING")
                    }
                    disabled={simulatingStatus}
                  >
                    Start Preparing
                  </button>
                )}

                {trackedOrder.order_status === "PREPARING" && (
                  <button
                    onClick={() =>
                      handleSimulateStatus("OUT_FOR_DELIVERY")
                    }
                    disabled={simulatingStatus}
                  >
                    Out for Delivery
                  </button>
                )}

                {trackedOrder.order_status === "OUT_FOR_DELIVERY" && (
                  <button
                    onClick={() =>
                      handleSimulateStatus("DELIVERED")
                    }
                    disabled={simulatingStatus}
                  >
                    Mark as Delivered
                  </button>
                )}

                {simulatingStatus && (
                  <p>Updating order status...</p>
                )}

                {simulationError && (
                  <p className="error-message">
                    {simulationError}
                  </p>
                )}
              </div>

              <p>
                <strong>Restaurant ID:</strong>{" "}
                {trackedOrder.restaurant_id}
              </p>

              <p>
                <strong>Total Amount:</strong> ₹
                {trackedOrder.total_amount}
              </p>

              <h4>Delivery Address</h4>

              <p>
                {trackedOrder.delivery_address.address_line}
              </p>

              <p>
                {trackedOrder.delivery_address.city} -{" "}
                {trackedOrder.delivery_address.pincode}
              </p>

              <h4>Ordered Items</h4>

              {trackedOrder.items.map((item, index) => (
                <div className="tracked-item" key={index}>
                  <p>
                    <strong>{item.dish_name}</strong>
                  </p>
                  <p>Quantity: {item.quantity}</p>
                  <p>Unit Price: ₹{item.unit_price}</p>
                  <p>
                    Subtotal: ₹
                    {(item.unit_price * item.quantity).toFixed(2)}
                  </p>
                </div>
              ))}

              <h4>Order Status History</h4>

              {trackedOrder.status_history.map((history, index) => (
                <div
                  className="status-history-item"
                  key={index}
                >
                  <p>
                    <strong>{history.status}</strong>
                  </p>
                  <p>{history.changed_at}</p>
                </div>
              ))}
            </div>
          )}
        </section>
      </main>
    </div>
  );
}

export default App;
