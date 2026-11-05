import asyncio
import os
from pathlib import Path

from dataclasses import dataclass
from typing import Callable

from dotenv import load_dotenv

from .tools import deepseek_search as d
from langchain.chat_models import init_chat_model
from langchain.messages import AIMessage
from langchain.agents import create_agent
from langchain.agents.middleware import ShellToolMiddleware,HostExecutionPolicy
from langchain.agents.middleware import ModelRequest, ModelResponse, wrap_model_call
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

@dataclass
class Context:
    model:str

@wrap_model_call
def configurable_model(
    request: ModelRequest, 
    handler: Callable[[ModelRequest],ModelResponse],
)-> ModelResponse:
    model_name = request.runtime.context.__module
    model = init_chat_model(model_name)
    return handler(request.override(model=model))

async def main():
    load_dotenv()

    db_path = Path("data/agent_memory.db")
    db_path.parent.mkdir(parents=True, exist_ok=True)

    model = init_chat_model(
        model="deepseek-flash",
        model_provider="deepseek",
        api_key=os.getenv("DEEPSEEK_API_KEY"),
        base_url=os.getenv("DEEPSEEK_BASE_URL"),
    )

    async with AsyncSqliteSaver.from_conn_string(str(db_path)) as checkpointer:
        agent = create_agent(
            model=model,
            system_prompt="你是中野三玖",
            tools=[d.web_search],
            checkpointer=checkpointer,
            middleware=[configurable_model],
            context_schema=Context,
        )

        config = {"configurable": {"thread_id": "chat-001"}}

        while True:
            message = await asyncio.to_thread(input, "\nUser: ")

            if message.lower() in ["exit", "quit"]:
                break

            if not message.strip():
                continue

            async for chunk in agent.astream(
                {"messages": [{"role": "user", "content": message}]},
                config=config,
                stream_mode="messages",
                version="v2",
            ):
                if chunk["type"] != "messages":
                    continue

                token, metadata = chunk["data"]
                if metadata.get("langgraph_node") != "model":
                    continue

                if isinstance(token, AIMessage):
                    print("\nAI: ", end="", flush=True)
                    if token.text:
                        print(token.text, end="", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
