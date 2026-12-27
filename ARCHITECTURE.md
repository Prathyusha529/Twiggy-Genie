# Twiggy Genie – System Architecture

## 1. Overview
Twiggy Genie is an AI-powered food ordering application that helps users discover restaurants, explore menus, receive recommendations, manage carts, and preview orders.

## 2. Technology Stack
- Frontend: React, Vite, JavaScript
- Backend: Python, FastAPI
- Database: MySQL
- AI Model: Ollama Llama 3.2 3B
- AI Integration: HTTPX
- Agent Communication: Model Context Protocol (MCP)
- Authentication: JWT

## 3. Architecture

User
  |
React Frontend
  |
FastAPI Backend
  |---------------- MySQL Database
  |
AI Service
  |
Ollama Model
  |
MCP Client
  |
MCP Server
  |
MySQL Database

## 4. Main Components

### Frontend
Displays restaurants, menus, recommendations, cart details, and order previews.

### Backend
Handles authentication, user profiles, restaurant information, cart operations, and order management.

### Database
Stores users, restaurants, dishes, addresses, carts, and orders.

### AI Service
Uses Ollama Llama 3.2 3B to interpret natural-language food requests and interact with MCP tools.

### MCP Server
Provides eight tools:
1. search_restaurants
2. get_menu
3. add_to_cart
4. view_cart
5. preview_order
6. place_order
7. track_order
8. cancel_order

## 5. Order Confirmation
1. User adds food to the cart.
2. Application generates an order preview.
3. Backend generates a confirmation ID.
4. User reviews the order.
5. User explicitly confirms the order.
6. Backend processes the order.

## 6. Security
- JWT-based authentication.
- User-specific cart and order access.
- Dietary and allergen-aware recommendations.
- Order confirmation safeguards.
- Instructions to treat restaurant data as untrusted input.

## 7. Project Status
This document describes the project architecture. Individual features and deployment requirements should be verified through testing.
