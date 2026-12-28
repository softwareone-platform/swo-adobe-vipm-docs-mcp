import re

import pytest
from mcp.client import Client

from vipmp_docs_mcp import server


@pytest.fixture
async def catalogue():
    async with Client(server.mcp) as client:
        prompts = (await client.list_prompts()).prompts
        tools = {tool.name for tool in (await client.list_tools()).tools}
        rendered = {}
        for prompt in prompts:
            required = {arg.name: "value" for arg in prompt.arguments or [] if arg.required}
            messages = (await client.get_prompt(prompt.name, required)).messages
            rendered[prompt.name] = messages[0].content.text
    return tools, rendered


async def test_prompts_only_name_tools_that_exist(catalogue):
    tools, rendered = catalogue
    named = {
        name
        for text in rendered.values()
        for name in re.findall(r"`(\w*vipmp_\w+)", text)
        if name not in rendered
    }

    result = named - tools

    assert result == set()


async def test_prompts_have_no_unfilled_braces(catalogue):
    _, rendered = catalogue

    result = [name for name, text in rendered.items() if "{{" in text or "}}" in text]

    assert result == []


async def test_walkthroughs_offer_tips_only_where_there_are_some(catalogue):
    _, rendered = catalogue

    result = {name for name, text in rendered.items() if "SoftwareOne operational tips on" in text}

    assert result == {"learn_customer_lifecycle"}
