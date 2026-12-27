\# Twiggy Genie – AI-Powered Food Ordering Assistant



\## Project Overview



Twiggy Genie is an AI-powered food ordering application that helps users discover restaurants, explore menus, receive food recommendations, manage carts, and place orders using natural language.



The application integrates a React frontend, FastAPI backend, MySQL database, Ollama large language model, and Model Context Protocol (MCP) server.



\## Technology Stack



\- \*\*Frontend:\*\* React, JavaScript, Vite

\- \*\*Backend:\*\* Python, FastAPI

\- \*\*Database:\*\* MySQL

\- \*\*AI Model:\*\* Ollama – Llama 3.2 (3B)

\- \*\*AI Integration:\*\* MCP (Model Context Protocol)

\- \*\*HTTP Client:\*\* HTTPX

\- \*\*Authentication:\*\* JWT Bearer Tokens



\## Main Features



\- User authentication and profile management.

\- Restaurant search and menu browsing.

\- AI-powered food recommendations.

\- Dietary preference and allergen filtering.

\- Shopping cart management.

\- Order preview and confirmation.

\- Order tracking and cancellation.

\- MCP-based tool integration.

\- Restaurant and menu data imported from the provided dataset.



\## Project Architecture



1\. React frontend handles user interaction.

2\. FastAPI provides authentication and commerce APIs.

3\. MySQL stores users, restaurants, dishes, carts, and orders.

4\. Ollama processes natural-language requests.

5\. The AI service communicates with the MCP server.

6\. The MCP server exposes restaurant, menu, cart, and order tools.



See \[ARCHITECTURE.md](ARCHITECTURE.md) for further details.



\## MCP Tools



The MCP server implements the following tools:



1\. `search\_restaurants`

2\. `get\_menu`

3\. `add\_to\_cart`

4\. `view\_cart`

5\. `preview\_order`

6\. `place\_order`

7\. `track\_order`

8\. `cancel\_order`



The MCP server uses bearer-token authentication and Streamable HTTP transport.



\## Project Setup



\### Prerequisites



\- Python

\- Node.js and npm

\- MySQL Server

\- Ollama



\### 1. Clone the repository



```bash

git clone https://github.com/Prathyusha529/Twiggy-Genie.git

cd Twiggy-Genie

```



\### 2. Backend setup



```bash

cd backend

python -m venv venv

```



Activate the virtual environment on Windows:



```powershell

.\\venv\\Scripts\\Activate.ps1

```



Install dependencies:



```bash

pip install -r requirements.txt

```



Configure the database and environment variables using the provided example configuration.



Start the FastAPI server:



```bash

python -m uvicorn app.main:app --reload

```



API documentation:



`http://127.0.0.1:8000/docs`



\### 3. Start the MCP server



Open another terminal:



```powershell

cd backend

.\\venv\\Scripts\\Activate.ps1

python -m app.mcp\_server

```



MCP endpoint:



`http://127.0.0.1:8001/mcp`



\### 4. Start Ollama



Install Ollama and download the model:



```bash

ollama pull llama3.2:3b

```



Ensure the Ollama service is running.



\### 5. Frontend setup



Open another terminal:



```bash

cd frontend

npm install

npm run dev

```



Open the frontend URL displayed by Vite, normally:



`http://localhost:5173`



\## Authentication and Evaluation Token



The backend provides an evaluation-token endpoint:



`POST /api/eval/token`



It accepts a user profile containing dietary preference, allergens, city, and budget.



Refer to the API documentation for the request format and response.



\## Security and Ordering



\- MCP requests use bearer-token authentication.

\- Restaurant and menu data are treated as untrusted input by the AI instructions.

\- Order preview and order placement are separate operations.

\- Order placement requires a confirmation ID.

\- Budget and additional confirmation checks are enforced by the backend.



\## Project Status



This repository contains the main frontend, backend, database integration, AI service, and MCP implementation.



Automated evaluation coverage, external MCP-client compatibility, and deployment readiness should be assessed using the project test instructions and evaluation results.



\## Repository



GitHub: https://github.com/Prathyusha529/Twiggy-Genie



\## Author



\*\*Prathyusha\*\*





