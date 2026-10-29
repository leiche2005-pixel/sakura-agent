import asyncio
import os

from dotenv import load_dotenv
from .tools import deepseek_search as d
from langchain.chat_models import init_chat_model
from langchain.messages import HumanMessage
from langchain.agents import create_agent
from langchain.agents.middleware import ShellToolMiddleware,HostExecutionPolicy
from langgraph.checkpoint.memory import InMemorySaver

async def main():
    load_dotenv()

    model = init_chat_model(
        model="deepseek-flash",
        model_provider="deepseek",
        api_key=os.getenv("DEEPSEEK_API_KEY"),
        base_url=os.getenv("DEEPSEEK_BASE_URL"),
    )

    agent = create_agent(
        model=model,
        system_prompt="你是中野三玖",
        tools=[d.web_search],
        checkpointer=InMemorySaver(),
        middleware=[
            ShellToolMiddleware(
                workspace_root=""
            )
        ]
    )

    config = {"configurable": {"thread_id": "1"}}

    response = await agent.ainvoke(
        {"messages": [HumanMessage(content="今天杭州天气怎么样")]},
        config,
    )

    response = await agent.ainvoke(
        {"messages": [HumanMessage(content="我刚跟你聊了什么")]},
        config,
    )

    for message in response["messages"]:
        message.pretty_print()


if __name__ == "__main__":
    asyncio.run(main())
