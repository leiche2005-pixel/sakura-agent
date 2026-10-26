import httpx
import os
import dotenv

dotenv.load_dotenv()

base_url = "https://api.deepseek.com/v1/tools"

api_key = os.getenv("DEEPSEEK_API_KEY")
async def search(query: str):
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }
        async with httpx.AsyncClient(base_url=base_url) as client:
            response = await client.post("/search", json={"query": query}, headers=headers)
            response.raise_for_status()
            return response.json()
