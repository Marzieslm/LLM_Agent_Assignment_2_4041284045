from autogen_agentchat.agents import AssistantAgent

from .prompt_loader import load_prompt

NAME = "Author"


def create_author(model_client) -> AssistantAgent:
    """Author agent: creates the draft story and rewrites it using the Editor's feedback."""
    return AssistantAgent(
        name=NAME,
        model_client=model_client,
        system_message=load_prompt("author.txt"),
    )
