import httpx
import os
import dotenv

base_url = "https://api.deepseek.com/v1/tools"



class DeepSeekClient:
    def __init__(self):
        dotenv.load_dotenv()
        self.api_key = os.getenv("DEEPSEEK_API_KEY")
    async def search(self, query: str):
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "json"
        }
        async with httpx.AsyncClient(base_url=base_url) as client:
            response = await client.post("/search", params={"query": query}, headers=headers)
            response.raise_for_status()
            return response.json()
    async def fetch_url(self, url: str):
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "json"
        }
        async with httpx.AsyncClient(base_url=base_url) as client:
            response = await client.post("/fetch", params={"url": url}, headers=headers)
            response.raise_for_status()
            return response.json()
