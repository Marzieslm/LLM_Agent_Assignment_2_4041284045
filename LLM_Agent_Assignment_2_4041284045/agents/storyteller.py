from autogen_agentchat.agents import AssistantAgent

from .prompt_loader import load_prompt

NAME = "Storyteller"


def create_storyteller(model_client) -> AssistantAgent:
    """Storyteller agent: turns the approved story into a warm read-aloud version."""
    return AssistantAgent(
        name=NAME,
        model_client=model_client,
        system_message=load_prompt("storyteller.txt"),
    )
