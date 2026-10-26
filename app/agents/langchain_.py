from dotenv import load_dotenv
from langchain.chat_models import init_chat_model
from langchain.messages import SystemMessage, HumanMessage, AIMessage
from langchain.agents import create_agent
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import BaseModel
import os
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
    tools=[],
    checkpointer=InMemorySaver(),
)
'''
response = agent.stream({
    "messages":
    [HumanMessage(content="请帮我写一首关于中野三玖的诗歌")
    ]},
     stream_mode="messages")
'''
config = {"configurable":{"thread_id":"1"}}

response = agent.invoke({"messages": [HumanMessage(content="请帮我写一首关于中野三玖的诗歌")]}, 
                        config,)

response = agent.invoke({"messages": [HumanMessage(content="我刚跟你聊了什么")]}, 
                        config,)

for message in response["messages"]:
    message.pretty_print()