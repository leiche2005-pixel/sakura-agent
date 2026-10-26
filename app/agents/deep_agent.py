import os
from deepagents import create_deep_agent


def search():
    
agent = create_deep_agent(
    model="openrouter:deepseek/deepseek-v4-flash",
    system_prompt="You are a helpful assistant.",
    tools=[search, fetch_url],
    memory=["./AGENTS.md"],
    skills=["./skills/"],
)