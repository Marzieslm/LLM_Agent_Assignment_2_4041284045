from autogen_agentchat.agents import AssistantAgent

from .prompt_loader import load_prompt

NAME = "Editor"


def create_editor(model_client) -> AssistantAgent:
    """Editor agent: checks a story against a checklist and returns JSON feedback."""
    return AssistantAgent(
        name=NAME,
        model_client=model_client,
        system_message=load_prompt("editor.txt"),
    )
