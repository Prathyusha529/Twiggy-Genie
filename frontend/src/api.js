
const API_BASE_URL = "http://127.0.0.1:8000";

// Common authentication headers
function getAuthHeaders() {
  return {
    "Content-Type": "application/json",
    Authorization: `Bearer ${localStorage.getItem("token")}`,
  };
}

// Get restaurants
export async function getRestaurants() {
  const response = await fetch(
    `${API_BASE_URL}/api/restaurants?city=Hyderabad&open_only=true`
  );

  if (!response.ok) {
    throw new Error("Unable to fetch restaurants");
  }

  return await response.json();
}

// Get restaurant menu
export async function getRestaurantMenu(restaurantId) {
  const response = await fetch(
    `${API_BASE_URL}/api/restaurants/${restaurantId}/menu`,
    {
      headers: getAuthHeaders(),
    }
  );

  if (!response.ok) {
    throw new Error("Unable to fetch restaurant menu");
  }

  return await response.json();
}

// Add dish to backend cart
export async function addToCartAPI(dishId, quantity = 1) {
  const response = await fetch(`${API_BASE_URL}/api/cart/add`, {
    method: "POST",
    headers: getAuthHeaders(),
    body: JSON.stringify({
      dish_id: dishId,
      quantity: quantity,
    }),
  });

  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.detail || "Unable to add dish to cart");
  }

  return data;
}

// Get backend cart
export async function getCartAPI() {
  const response = await fetch(`${API_BASE_URL}/api/cart`, {
    headers: getAuthHeaders(),
  });

  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.detail || "Unable to fetch cart");
  }

  return data;
}


// Update cart item quantity
export async function updateCartAPI(cartItemId, quantity) {
  const response = await fetch(
    `${API_BASE_URL}/api/cart/update/${cartItemId}`,
    {
      method: "PUT",
      headers: getAuthHeaders(),
      body: JSON.stringify({ quantity }),
    }
  );

  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.detail || "Unable to update cart item");
  }

  return data;
}

// Remove item from cart
export async function removeCartItemAPI(cartItemId) {
  const response = await fetch(
    `${API_BASE_URL}/api/cart/remove/${cartItemId}`,
    {
      method: "DELETE",
      headers: getAuthHeaders(),
    }
  );

  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.detail || "Unable to remove cart item");
  }

  return data;
}


// Generate order preview
export async function previewOrderAPI(addressId) {
  const response = await fetch(
    `${API_BASE_URL}/api/orders/preview`,
    {
      method: "POST",
      headers: getAuthHeaders(),
      body: JSON.stringify({
        address_id: addressId,
      }),
    }
  );

  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.detail || "Unable to preview order");
  }

  return data;
}

// Place confirmed order
export async function placeOrderAPI(
  confirmationId,
  budgetConfirmation,
  extraConfirmation
) {
  const response = await fetch(
    `${API_BASE_URL}/api/orders/place`,
    {
      method: "POST",
      headers: getAuthHeaders(),
      body: JSON.stringify({
        confirmation_id: confirmationId,
        budget_confirmation: budgetConfirmation,
        extra_confirmation: extraConfirmation,
      }),
    }
  );

  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.detail || "Unable to place order");
  }

  return data;
}

// Track order
export async function trackOrderAPI(orderId) {
  const response = await fetch(
    `${API_BASE_URL}/api/orders/${orderId}`,
    {
      headers: getAuthHeaders(),
    }
  );

  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.detail || "Unable to track order");
  }

  return data;
}

// Update order status (Development Simulator)
export async function simulateOrderStatusAPI(orderId, nextStatus) {
  const response = await fetch(
    `${API_BASE_URL}/api/orders/${orderId}/simulate-status`,
    {
      method: "POST",
      headers: getAuthHeaders(),
      body: JSON.stringify({
        next_status: nextStatus,
      }),
    }
  );

  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.detail || "Unable to update order status");
  }

  return data;
}

// Send message to Twiggy Genie AI
export async function sendAIChat(message) {
  const response = await fetch(`${API_BASE_URL}/api/ai/chat`, {
    method: "POST",
    headers: getAuthHeaders(),
    body: JSON.stringify({ message }),
  });

  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.detail || "Unable to get AI response");
  }

  return data;
}


// Get food recommendations from MySQL
export async function getAIRecommendations(
  message,
  maxPrice,
  minSpiceLevel,
  maxSpiceLevel
) {
  const response = await fetch(
    `${API_BASE_URL}/api/ai/recommendations`,
    {
      method: "POST",
      headers: getAuthHeaders(),
      body: JSON.stringify({
        message,
        ...(maxPrice !== undefined && { max_price: maxPrice }),
        ...(minSpiceLevel !== undefined && {
          min_spice_level: minSpiceLevel,
        }),
        ...(maxSpiceLevel !== undefined && {
          max_spice_level: maxSpiceLevel,
        }),
      }),
    }
  );

  if (!response.ok) {
    throw new Error("Failed to get food recommendations");
  }

  return response.json();
}