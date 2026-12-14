"""LLM Service for managing LLM provider integrations."""

import asyncio
import time
from typing import Dict, List, Optional, Any, AsyncGenerator
from datetime import datetime
import logging

from .llm_providers import (
    LLMProviderFactory,
    CredentialManager,
    BaseLLMProvider,
    LLMRequest,
    LLMResponse,
    LLMMessage,
    LLMError,
    LLMProviderType,
    LLMConnectionError,
    LLMRateLimitError,
    LLMToolsNotSupportedError,
    ToolDefinition,
    is_tools_unsupported_error,
)
from ..models.agent import LLMProvider, AgentConfig

logger = logging.getLogger(__name__)



from ..config.settings import settings
from ..core.tracing import chat_span, record_chat_response

class GlobalRateLimiter:
    """Global rate limiter for LLM calls."""
    
    _instance = None
    _lock = asyncio.Lock()
    _timestamps: List[float] = []
    _period_seconds = 60
    
    @classmethod
    async def acquire(cls):
        """Acquire a rate limit slot, waiting if necessary."""
        # Get limit from settings
        max_calls = settings.llm.rate_limit_per_minute
        
        async with cls._lock:
            now = time.time()
            # Remove timestamps older than the period
            cls._timestamps = [t for t in cls._timestamps if now - t < cls._period_seconds]
            
            if len(cls._timestamps) >= max_calls:
                # Calculate wait time
                oldest = cls._timestamps[0]
                wait_time = (oldest + cls._period_seconds) - now
                
                if wait_time > 0:
                    logger.warning(f"Rate limit reached ({max_calls}/min). Waiting {wait_time:.2f}s...")
                    await asyncio.sleep(wait_time)
                    
                    # Re-check after waiting (conceptually redundant if we hold lock, but good for safety)
                    now = time.time()
                    cls._timestamps = [t for t in cls._timestamps if now - t < cls._period_seconds]
            
            cls._timestamps.append(time.time())
            logger.debug(f"Rate limit slot acquired. Active calls in window: {len(cls._timestamps)}")


class LLMService:
    """Service for managing LLM provider integrations and requests."""
    
    def __init__(self, credential_manager: Optional[CredentialManager] = None):
        """Initialize LLM service.
        
        Args:
            credential_manager: Optional credential manager instance
        """
        self.credential_manager = credential_manager or CredentialManager()
        self.provider_factory = LLMProviderFactory(self.credential_manager)
        self.logger = logging.getLogger(__name__)
        
        # Request tracking for rate limiting and monitoring
        self._request_stats: Dict[str, Dict[str, Any]] = {}
        
        # Fallback configuration
        self._fallback_enabled = True
        self._fallback_order = [
            LLMProviderType.OLLAMA,
            LLMProviderType.OPENAI,
            LLMProviderType.ANTHROPIC
        ]
    
    async def store_credentials(
        self,
        provider_type: str,
        credentials: Dict[str, Any]
    ) -> bool:
        """Store LLM provider credentials.
        
        Args:
            provider_type: LLM provider type string
            credentials: Credentials dictionary
            
        Returns:
            True if credentials stored successfully
            
        Raises:
            LLMError: If credential storage fails
        """
        try:
            # Convert string to enum
            provider_enum = LLMProviderType(provider_type)
            
            # Store encrypted credentials
            storage_key = await self.credential_manager.store_credentials(
                provider_enum, credentials
            )
            
            # Validate credentials by creating provider
            provider = await self.provider_factory.create_provider(
                provider_enum
            )
            
            is_valid = await provider.validate_credentials()
            
            # Update validation status
            await self.credential_manager.validate_and_update_credentials(
                provider_enum, is_valid
            )
            
            self.logger.info(f"Stored and validated credentials for {provider_type}")
            return is_valid
            
        except ValueError as e:
            raise LLMError(
                message=f"Invalid provider type: {provider_type}",
                provider=provider_type,
                error_code="INVALID_PROVIDER_TYPE"
            )
        except Exception as e:
            raise LLMError(
                message=f"Failed to store credentials: {str(e)}",
                provider=provider_type,
                error_code="CREDENTIAL_STORAGE_ERROR",
                original_error=e
            )
    
    async def validate_credentials(
        self,
        provider_type: str
    ) -> bool:
        """Validate stored LLM provider credentials.
        
        Args:
            provider_type: LLM provider type string
            
        Returns:
            True if credentials are valid
        """
        try:
            provider_enum = LLMProviderType(provider_type)
            provider = await self.provider_factory.get_or_create_provider(
                provider_enum
            )
            
            is_valid = await provider.validate_credentials()
            
            # Update validation status
            await self.credential_manager.validate_and_update_credentials(
                provider_enum, is_valid
            )
            
            return is_valid
            
        except Exception as e:
            self.logger.error(f"Credential validation failed for {provider_type}: {e}")
            return False
    
    async def get_available_models(
        self,
        provider_type: str
    ) -> List[str]:
        """Get available models for a provider.
        
        Args:
            provider_type: LLM provider type string
            
        Returns:
            List of available model names
            
        Raises:
            LLMError: If provider access fails
        """
        try:
            provider_enum = LLMProviderType(provider_type)
            provider = await self.provider_factory.get_or_create_provider(
                provider_enum
            )
            
            return await provider.get_available_models()
            
        except Exception as e:
            raise LLMError(
                message=f"Failed to get models for {provider_type}: {str(e)}",
                provider=provider_type,
                error_code="MODEL_LIST_ERROR",
                original_error=e
            )
    
    async def generate_response(
        self,
        messages: List[Dict[str, str]],
        agent_config: AgentConfig,
        stream: bool = False,
        credentials: Optional[Dict[str, Any]] = None
    ) -> LLMResponse:
        """Generate a response from role/content message dicts (no tools)."""
        return await self.generate(
            [LLMMessage(role=msg["role"], content=msg["content"]) for msg in messages],
            agent_config,
            stream=stream,
            credentials=credentials,
        )

    async def generate(
        self,
        messages: List[LLMMessage],
        agent_config: AgentConfig,
        tools: Optional[List[ToolDefinition]] = None,
        tool_choice: Optional[str] = None,
        stream: bool = False,
        credentials: Optional[Dict[str, Any]] = None
    ) -> LLMResponse:
        """Generate response using configured LLM provider.
        
        Args:
            messages: List of message dictionaries with 'role' and 'content'
            agent_config: Agent configuration containing LLM settings
            stream: Whether to stream the response
            credentials: Optional custom credentials to use
            
        Returns:
            LLM response object
            
        Raises:
            LLMError: If response generation fails
        """
        provider_name = getattr(agent_config.llm_provider, "value", agent_config.llm_provider)
        with chat_span(
            provider_name,
            agent_config.model,
            tool_count=len(tools or []),
            temperature=agent_config.temperature,
            max_tokens=agent_config.max_tokens,
        ) as span:
            response = await self._generate(messages, agent_config, tools, tool_choice, stream, credentials)
            record_chat_response(span, response)
            return response

    async def _generate(
        self,
        messages: List[LLMMessage],
        agent_config: AgentConfig,
        tools: Optional[List[ToolDefinition]],
        tool_choice: Optional[str],
        stream: bool,
        credentials: Optional[Dict[str, Any]],
    ) -> LLMResponse:
        # Enforce rate limit
        await GlobalRateLimiter.acquire()
        
        start_time = time.time()
        
        try:
            # Create LLM request
            request = LLMRequest(
                messages=messages,
                model=agent_config.model,
                temperature=agent_config.temperature,
                max_tokens=agent_config.max_tokens,
                top_p=agent_config.top_p,
                top_k=agent_config.top_k,
                stop_sequences=agent_config.stop_sequences,
                stream=stream,
                tools=tools or None,
                tool_choice=tool_choice if tools else None,
                output_schema=getattr(agent_config, "output_schema", None),
                output_schema_name=getattr(agent_config, "output_schema_name", None),
            )
            
            # Get provider - handle both enum and string values
            if hasattr(agent_config.llm_provider, 'value'):
                # It's an enum
                provider_enum = LLMProviderType(agent_config.llm_provider.value)
            else:
                # It's a string
                provider_enum = LLMProviderType(agent_config.llm_provider)
            
            # Create provider with custom credentials if provided
            if credentials:
                logger.info(f"Creating provider {provider_enum.value} with custom credentials")
                provider = await self.provider_factory.create_provider(
                    provider_type=provider_enum,
                    credentials=credentials
                )
            else:
                provider = await self.provider_factory.get_or_create_provider(
                    provider_enum
                )
            
            # Generate response with fallback
            response = await self._generate_with_fallback(
                request, provider, agent_config
            )
            
            # Track request statistics
            self._track_request_stats(
                provider_enum.value, 
                response.usage.total_tokens,
                time.time() - start_time,
                True
            )
            
            return response
            
        except Exception as e:
            # Track failed request - handle both enum and string values
            provider_value = agent_config.llm_provider
            if hasattr(provider_value, 'value'):
                provider_value = provider_value.value
            
            self._track_request_stats(
                provider_value,
                0,
                time.time() - start_time,
                False
            )
            
            if tools and not isinstance(e, LLMToolsNotSupportedError) and is_tools_unsupported_error(e):
                # The model or endpoint can't take tools; the agent runtime falls back
                # to prompt-based tool selection on this error.
                raise LLMToolsNotSupportedError(
                    message=str(e),
                    provider=getattr(agent_config.llm_provider, "value", agent_config.llm_provider),
                    error_code="TOOLS_NOT_SUPPORTED",
                    original_error=e,
                ) from e
            if isinstance(e, LLMError):
                raise e
            else:
                provider_value = agent_config.llm_provider
                if hasattr(provider_value, 'value'):
                    provider_value = provider_value.value
                
                raise LLMError(
                    message=f"Failed to generate response: {str(e)}",
                    provider=provider_value,
                    error_code="RESPONSE_GENERATION_ERROR",
                    original_error=e
                )
    
    async def stream_response(
        self,
        messages: List[Dict[str, str]],
        agent_config: AgentConfig,
        credentials: Optional[Dict[str, Any]] = None
    ) -> AsyncGenerator[str, None]:
        """Stream response using configured LLM provider.
        
        Args:
            messages: List of message dictionaries with 'role' and 'content'
            agent_config: Agent configuration containing LLM settings
            credentials: Optional custom credentials to use
            
        Yields:
            Response content chunks
            
        Raises:
            LLMError: If streaming fails
        """
        # Enforce rate limit
        await GlobalRateLimiter.acquire()
        
        try:
            # Convert messages to LLMMessage objects
            llm_messages = [
                LLMMessage(role=msg["role"], content=msg["content"])
                for msg in messages
            ]
            
            # Create LLM request
            request = LLMRequest(
                messages=llm_messages,
                model=agent_config.model,
                temperature=agent_config.temperature,
                max_tokens=agent_config.max_tokens,
                top_p=agent_config.top_p,
                top_k=agent_config.top_k,
                stop_sequences=agent_config.stop_sequences,
                stream=True
            )
            
            # Get provider - handle both enum and string values
            if hasattr(agent_config.llm_provider, 'value'):
                # It's an enum
                provider_enum = LLMProviderType(agent_config.llm_provider.value)
            else:
                # It's a string
                provider_enum = LLMProviderType(agent_config.llm_provider)
            
            # Create provider with custom credentials if provided
            if credentials:
                logger.info(f"Creating streaming provider {provider_enum.value} with custom credentials")
                provider = await self.provider_factory.create_provider(
                    provider_type=provider_enum,
                    credentials=credentials
                )
            else:
                provider = await self.provider_factory.get_or_create_provider(
                    provider_enum
                )
            
            # Stream response
            async for chunk in provider.stream_response(request):
                yield chunk
                
        except Exception as e:
            if isinstance(e, LLMError):
                raise e
            else:
                raise LLMError(
                    message=f"Failed to stream response: {str(e)}",
                    provider=agent_config.llm_provider.value,
                    error_code="RESPONSE_STREAMING_ERROR",
                    original_error=e
                )
    
    async def get_provider_health(
        self,
        provider_type: Optional[str] = None
    ) -> Dict[str, Any]:
        """Get health status for providers.
        
        Args:
            provider_type: Optional specific provider type to check
            
        Returns:
            Health status dictionary
        """
        if provider_type:
            # Check specific provider
            try:
                provider_enum = LLMProviderType(provider_type)
                provider = await self.provider_factory.get_or_create_provider(
                    provider_enum
                )
                return await provider.health_check()
            except Exception as e:
                return {
                    "status": "unhealthy",
                    "error": str(e),
                    "provider": provider_type
                }
        else:
            # Check all providers
            health_status = {}
            for provider_enum in LLMProviderType:
                try:
                    provider = await self.provider_factory.get_provider(
                        provider_enum
                    )
                    if provider:
                        health_status[provider_enum.value] = await provider.health_check()
                    else:
                        health_status[provider_enum.value] = {
                            "status": "not_configured",
                            "message": "Provider not configured"
                        }
                except Exception as e:
                    health_status[provider_enum.value] = {
                        "status": "unhealthy",
                        "error": str(e)
                    }
            
            return health_status
    
    async def list_providers(
        self
    ) -> List[Dict[str, Any]]:
        """List all available providers with their status.
        
        Returns:
            List of provider information
        """
        return await self.provider_factory.list_available_providers()
    
    def get_request_statistics(self) -> Dict[str, Any]:
        """Get request statistics for monitoring.
        
        Returns:
            Request statistics dictionary
        """
        return dict(self._request_stats)
    
    async def _generate_with_fallback(
        self,
        request: LLMRequest,
        primary_provider: BaseLLMProvider,
        agent_config: AgentConfig
    ) -> LLMResponse:
        """Generate response with fallback to other providers.
        
        Args:
            request: LLM request object
            primary_provider: Primary provider to try first
            agent_config: Agent configuration
            
        Returns:
            LLM response object
            
        Raises:
            LLMError: If all providers fail
        """
        errors = []
        
        # Try primary provider first
        try:
            return await self._generate_with_retry(primary_provider, request)
        except (LLMConnectionError, LLMRateLimitError) as e:
            errors.append(f"{primary_provider.provider_type.value}: {str(e)}")
            self.logger.warning(f"Primary provider failed: {e}")
        except Exception as e:
            # For other errors, don't try fallback
            raise e
        
        # Try fallback providers if enabled
        if not self._fallback_enabled:
            raise LLMError(
                message=f"Primary provider failed and fallback disabled: {errors[0]}",
                provider=primary_provider.provider_type.value,
                error_code="PRIMARY_PROVIDER_FAILED"
            )
        
        # Try fallback providers
        for fallback_type in self._fallback_order:
            if fallback_type == primary_provider.provider_type:
                continue  # Skip primary provider
            
            try:
                fallback_provider = await self.provider_factory.get_provider(
                    fallback_type
                )
                
                if not fallback_provider:
                    continue  # Skip if not configured
                
                # Adjust request for fallback provider
                fallback_request = self._adjust_request_for_provider(
                    request, fallback_type
                )
                
                response = await self._generate_with_retry(fallback_provider, fallback_request)
                
                # Add fallback metadata
                response.metadata["fallback_used"] = True
                response.metadata["primary_provider"] = primary_provider.provider_type.value
                response.metadata["fallback_provider"] = fallback_type.value
                
                self.logger.info(f"Fallback successful: {fallback_type.value}")
                return response
                
            except Exception as e:
                errors.append(f"{fallback_type.value}: {str(e)}")
                self.logger.warning(f"Fallback provider {fallback_type.value} failed: {e}")
                continue
        
        # All providers failed
        raise LLMError(
            message=f"All providers failed: {'; '.join(errors)}",
            provider="fallback_system",
            error_code="ALL_PROVIDERS_FAILED"
        )

    async def _generate_with_retry(self, provider: BaseLLMProvider, request: LLMRequest) -> LLMResponse:
        """Generate response with retry for 503 errors."""
        max_retries = 3
        for attempt in range(max_retries):
            try:
                return await provider.generate_response(request)
            except Exception as e:
                # Check if it's a 503 error (Service Unavailable)
                # LLM providers might raise different exceptions, check for '503' in message or status code
                is_503 = "503" in str(e)
                if hasattr(e, "status_code") and e.status_code == 503:
                    is_503 = True
                
                if is_503:
                    if attempt < max_retries - 1:
                        self.logger.warning(f"Received 503 error from {provider.provider_type.value}. Sleeping for 60s (Attempt {attempt + 1}/{max_retries})...")
                        await asyncio.sleep(60)
                        continue
                
                raise e
        return await provider.generate_response(request)
    
    def _adjust_request_for_provider(
        self, 
        request: LLMRequest, 
        provider_type: LLMProviderType
    ) -> LLMRequest:
        """Adjust request parameters for specific provider.
        
        Args:
            request: Original request
            provider_type: Target provider type
            
        Returns:
            Adjusted request
        """
        # Create a copy of the request
        adjusted_request = LLMRequest(
            messages=request.messages,
            model=request.model,
            temperature=request.temperature,
            max_tokens=request.max_tokens,
            top_p=request.top_p,
            top_k=request.top_k,
            stop_sequences=request.stop_sequences,
            stream=request.stream,
            tools=request.tools,
            tool_choice=request.tool_choice,
            output_schema=request.output_schema,
            output_schema_name=request.output_schema_name,
            metadata=request.metadata
        )
        
        # Adjust model name for different providers
        if provider_type == LLMProviderType.OLLAMA:
            # Use a default Ollama model
            adjusted_request.model = "llama3.2"
        elif provider_type == LLMProviderType.OPENAI:
            # Use a default OpenAI model
            adjusted_request.model = "gpt-3.5-turbo"
        elif provider_type == LLMProviderType.ANTHROPIC:
            # Use a default Anthropic model
            adjusted_request.model = "claude-3-haiku-20240307"
        
        return adjusted_request
    
    def _track_request_stats(
        self,
        provider: str,
        tokens: int,
        duration: float,
        success: bool
    ) -> None:
        """Track request statistics.
        
        Args:
            provider: Provider name
            tokens: Number of tokens used
            duration: Request duration in seconds
            success: Whether request was successful
        """
        if provider not in self._request_stats:
            self._request_stats[provider] = {
                "total_requests": 0,
                "successful_requests": 0,
                "failed_requests": 0,
                "total_tokens": 0,
                "total_duration": 0.0,
                "average_duration": 0.0,
                "last_request": None
            }
        
        stats = self._request_stats[provider]
        stats["total_requests"] += 1
        stats["total_tokens"] += tokens
        stats["total_duration"] += duration
        stats["average_duration"] = stats["total_duration"] / stats["total_requests"]
        stats["last_request"] = datetime.utcnow().isoformat()
        
        if success:
            stats["successful_requests"] += 1
        else:
            stats["failed_requests"] += 1