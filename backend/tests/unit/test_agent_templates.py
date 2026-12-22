"""The models the built-in agent templates ask for."""

import pytest

from shared.services.agent_templates import AgentTemplateService
from shared.services.llm_providers.pricing import has_known_cost


@pytest.mark.parametrize("template", AgentTemplateService.list_templates(), ids=lambda t: t.id)
def test_template_model_can_be_used(template):
    config = template.default_config
    if config.llm_provider.value == "ollama":
        # The only chat model the shipped Ollama image pulls.
        assert config.model == "llama3.2"
    else:
        assert has_known_cost(config.llm_provider.value, config.model)
