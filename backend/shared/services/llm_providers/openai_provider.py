"""OpenAI LLM provider implementation.

OpenAI itself is called through the Responses API: GPT-6 models take function
tools only there (https://developers.openai.com/api/docs/models/gpt-6-luna).
With another base URL (``OPENAI_BASE_URL``: LM Studio, vLLM and other
OpenAI-compatible servers) the adapter uses Chat Completions, which they all have.
"""

import re
import time
from typing import Dict, List, Optional, Any, AsyncGenerator
import openai
from openai import AsyncOpenAI

from .tools import (
    apply_openai_tool_params,
    apply_responses_tool_params,
    from_openai_message,
    from_responses_output,
    reasoning_state,
    to_openai_messages,
    to_responses_input,
)
from .pricing import call_cost
from .structured_output import apply_openai_output_params, apply_responses_output_params
from .base import (
    BaseLLMProvider, 
    LLMProviderConfig, 
    LLMRequest, 
    LLMResponse, 
    LLMUsage,
    LLMMessage,
    LLMError,
    LLMAuthenticationError,
    LLMRateLimitError,
    LLMProviderType
)


# GPT-4 and earlier don't reason and take a temperature. For every later model it
# is an error, or allowed only with reasoning turned off, so it isn't sent.
_NON_REASONING = re.compile(r"(ft:)?(gpt-3\.5|gpt-4|chatgpt-4)")


def is_reasoning_model(model: str) -> bool:
    """Whether an OpenAI model reasons. Unknown names count as reasoning models, as all new ones are."""
    return not _NON_REASONING.match((model or "").strip().lower())


class OpenAIConfig(LLMProviderConfig):
    """OpenAI-specific configuration."""
    
    organization: Optional[str] = None
    max_tokens_per_minute: int = 90000
    requests_per_minute: int = 3500
    timeout: int = 300  # reasoning models can take minutes to answer
    
    def __init__(self, **data):
        if "provider_type" not in data:
            data["provider_type"] = LLMProviderType.OPENAI
        super().__init__(**data)


class OpenAIProvider(BaseLLMProvider):
    """OpenAI LLM provider implementation."""
    
    def __init__(self, config: OpenAIConfig, credentials: Dict[str, Any]):
        super().__init__(config, credentials)
        self.config: OpenAIConfig = config
        
        # Extract credentials
        self.api_key = credentials.get("api_key")
        self.organization = credentials.get("organization", config.organization)
        # The model's API Base; None leaves it to OPENAI_BASE_URL or OpenAI itself
        self.base_url = (credentials.get("base_url") or "").strip().rstrip("/") or None
        if self.base_url == "https://api.openai.com":
            self.base_url += "/v1"
        
        if not self.api_key:
            raise LLMError(
                message="OpenAI API key is required",
                provider=self.provider_type.value,
                error_code="MISSING_API_KEY"
            )
    
    async def initialize(self) -> None:
        """Initialize OpenAI provider."""
        try:
            # Initialize OpenAI client
            self._client = AsyncOpenAI(
                api_key=self.api_key,
                organization=self.organization,
                base_url=self.base_url,
                timeout=self.config.timeout
            )
            
            # Test connection by listing models
            models = await self._client.models.list()
            self.logger.info(f"OpenAI provider initialized successfully with {len(models.data)} models")
            
        except openai.AuthenticationError as e:
            raise LLMAuthenticationError(
                message="Invalid OpenAI API key",
                provider=self.provider_type.value,
                original_error=e
            )
        except Exception as e:
            raise self._handle_error(e, "Failed to initialize OpenAI provider")
    
    async def validate_credentials(self) -> bool:
        """Validate OpenAI credentials."""
        try:
            await self.ensure_initialized()
            # Try to list models as a credential test
            await self._client.models.list()
            return True
        except Exception as e:
            self.logger.error(f"OpenAI credential validation failed: {e}")
            return False
    
    async def get_available_models(self) -> List[str]:
        """Get list of available OpenAI models."""
        try:
            await self.ensure_initialized()
            models = await self._client.models.list()
            
            # Filter for chat models
            chat_models = []
            for model in models.data:
                if any(prefix in model.id for prefix in ["gpt-", "text-davinci"]):
                    chat_models.append(model.id)
            
            return sorted(chat_models)
            
        except Exception as e:
            raise self._handle_error(e, "Failed to get available models")
    
    def _uses_responses_api(self) -> bool:
        """True for OpenAI's own API (also its regional hosts), False for OpenAI-compatible servers."""
        host = self._client.base_url.host
        return host == "api.openai.com" or host.endswith(".api.openai.com")

    @staticmethod
    def _responses_params(request: LLMRequest) -> Dict[str, Any]:
        """Responses API parameters for a request."""
        params: Dict[str, Any] = {
            "model": request.model,
            "input": to_responses_input(request.messages, request.model),
            "max_output_tokens": request.max_tokens,
            "store": False,  # stored by default otherwise; the conversation is kept here
        }
        if is_reasoning_model(request.model):
            # Nothing is stored, so the reasoning has to come back with the calls to be sent again
            params["include"] = ["reasoning.encrypted_content"]
        else:
            params["temperature"] = request.temperature
        apply_responses_tool_params(params, request)
        apply_responses_output_params(params, request)
        return params

    async def _generate_with_responses(self, request: LLMRequest, start_time: float) -> LLMResponse:
        response = await self._client.responses.create(**self._responses_params(request))
        response_time_ms = int((time.time() - start_time) * 1000)
        if response.status == "failed":
            raise self._failed_response_error(response)

        content, tool_calls, refused = from_responses_output(response.output)
        if refused:
            finish_reason = "refusal"
        elif response.status == "incomplete":
            reason = response.incomplete_details.reason if response.incomplete_details else None
            finish_reason = "length" if reason == "max_output_tokens" else (reason or "incomplete")
        else:
            finish_reason = "tool_calls" if tool_calls else "stop"
        if finish_reason != "tool_calls":
            # Cut off or declined part-way: the calls may be incomplete, so none may run
            tool_calls = []

        usage = response.usage
        return LLMResponse(
            content=content,
            tool_calls=tool_calls,
            model=response.model,
            usage=LLMUsage(
                prompt_tokens=usage.input_tokens if usage else 0,
                completion_tokens=usage.output_tokens if usage else 0,
                total_tokens=usage.total_tokens if usage else 0,
                cost=self._calculate_cost(request.model, usage),
            ),
            finish_reason=finish_reason,
            response_time_ms=response_time_ms,
            provider=self.provider_type.value,
            provider_state=reasoning_state("openai", request.model, response.output, ("reasoning",))
            if tool_calls else None,
            metadata={"id": response.id, "created": response.created_at, "object": response.object},
        )

    def _failed_response_error(self, response: Any) -> LLMError:
        error = getattr(response, "error", None)
        message = getattr(error, "message", None) or "no reason given"
        if getattr(error, "code", None) == "rate_limit_exceeded":
            return LLMRateLimitError(message=message, provider=self.provider_type.value)
        return LLMError(message=f"OpenAI failed to generate a response: {message}", provider=self.provider_type.value)

    async def generate_response(self, request: LLMRequest) -> LLMResponse:
        """Generate response from OpenAI."""
        start_time = time.time()
        
        try:
            await self.ensure_initialized()
            if self._uses_responses_api():
                return await self._generate_with_responses(request, start_time)
            
            # Convert messages to OpenAI format (incl. tool calls and results)
            openai_messages = to_openai_messages(request.messages)
            
            # Prepare request parameters
            params = {
                "model": request.model,
                "messages": openai_messages,
                "temperature": request.temperature,
                "max_tokens": request.max_tokens,
                "stream": False
            }
            
            # Add tools if provided
            apply_openai_tool_params(params, request)
            apply_openai_output_params(params, request)
            
            # Make request
            response = await self._client.chat.completions.create(**params)
            response_time_ms = int((time.time() - start_time) * 1000)
            
            # Extract response content
            content = ""
            tool_calls = []
            if response.choices and len(response.choices) > 0:
                choice = response.choices[0]
                if choice.message and choice.message.content:
                    content = choice.message.content
                if choice.message:
                    tool_calls = from_openai_message(choice.message)
            
            # Calculate cost
            cost = self._calculate_cost(request.model, response.usage)
            
            # Create usage object
            usage = LLMUsage(
                prompt_tokens=response.usage.prompt_tokens if response.usage else 0,
                completion_tokens=response.usage.completion_tokens if response.usage else 0,
                total_tokens=response.usage.total_tokens if response.usage else 0,
                cost=cost
            )
            
            return LLMResponse(
                content=content,
                tool_calls=tool_calls,
                model=response.model,
                usage=usage,
                finish_reason=response.choices[0].finish_reason if response.choices else "unknown",
                response_time_ms=response_time_ms,
                provider=self.provider_type.value,
                metadata={
                    "system_fingerprint": getattr(response, "system_fingerprint", None),
                    "created": response.created,
                    "object": response.object
                }
            )
            
        except openai.AuthenticationError as e:
            raise LLMAuthenticationError(
                message="OpenAI authentication failed",
                provider=self.provider_type.value,
                original_error=e
            )
        except openai.RateLimitError as e:
            raise LLMRateLimitError(
                message="OpenAI rate limit exceeded",
                provider=self.provider_type.value,
                retry_after=getattr(e, "retry_after", None),
                original_error=e
            )
        except Exception as e:
            raise self._handle_error(e, "Failed to generate response")
    
    async def stream_response(self, request: LLMRequest) -> AsyncGenerator[str, None]:
        """Stream response from OpenAI."""
        try:
            await self.ensure_initialized()
            if self._uses_responses_api():
                async for event in await self._client.responses.create(**self._responses_params(request), stream=True):
                    if event.type == "response.output_text.delta":
                        yield event.delta
                    elif event.type == "response.failed":
                        raise self._failed_response_error(event.response)
                    elif event.type == "error":
                        raise LLMError(message=event.message, provider=self.provider_type.value)
                return
            
            # Convert messages to OpenAI format (incl. tool calls and results)
            openai_messages = to_openai_messages(request.messages)
            
            # Prepare request parameters
            params = {
                "model": request.model,
                "messages": openai_messages,
                "temperature": request.temperature,
                "max_tokens": request.max_tokens,
                "stream": True
            }
            
            # Add tools if provided
            apply_openai_tool_params(params, request)
            apply_openai_output_params(params, request)
            
            # Make streaming request
            stream = await self._client.chat.completions.create(**params)
            
            async for chunk in stream:
                if chunk.choices and len(chunk.choices) > 0:
                    choice = chunk.choices[0]
                    if choice.delta and choice.delta.content:
                        yield choice.delta.content
                        
        except Exception as e:
            raise self._handle_error(e, "Failed to stream response")
    
    async def health_check(self) -> Dict[str, Any]:
        """Check OpenAI health status."""
        try:
            start_time = time.time()
            models = await self._client.models.list()
            response_time = time.time() - start_time
            
            return {
                "status": "healthy",
                "response_time_ms": int(response_time * 1000),
                "available_models": len(models.data),
                "organization": self.organization,
                "models": [model.id for model in models.data[:5]]  # First 5 models
            }
            
        except Exception as e:
            return {
                "status": "unhealthy",
                "error": str(e),
                "organization": self.organization
            }
    
    async def estimate_cost(self, request: LLMRequest) -> Optional[float]:
        """Estimate request cost (upper bound for output: max_tokens), or None if the price is unknown."""
        input_text = " ".join([msg.content or "" for msg in request.messages])
        return call_cost("openai", request.model, len(input_text) // 4, request.max_tokens or 0)

    def _calculate_cost(self, model: str, usage) -> Optional[float]:
        """Cost of a call from its reported usage, or None if the price is unknown."""
        if not usage:
            return None
        if hasattr(usage, "input_tokens"):  # Responses API
            prompt, completion, details = usage.input_tokens, usage.output_tokens, usage.input_tokens_details
        else:
            prompt, completion = usage.prompt_tokens, usage.completion_tokens
            details = getattr(usage, "prompt_tokens_details", None)
        return call_cost(
            "openai", model, prompt or 0, completion or 0,
            cached_tokens=getattr(details, "cached_tokens", None) or 0,
            cache_write_tokens=getattr(details, "cache_write_tokens", None) or 0,
        )
