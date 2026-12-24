"""Turning a chain run into a chat reply.

Shared by the chat endpoint and by chains that continue after a tool
approval, which post their reply to the chat later.
"""

import ast
import json
import logging
import uuid
from typing import Any, Dict, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.models.chain import ChainExecution
from shared.models.chat import ChatMessage, ChatSession, MessageRole
from shared.services.tool_approval import describe_waiting

logger = logging.getLogger(__name__)


def response_text_from_output(output_data: Any) -> str:
    """Find the human-readable answer in a chain's output."""

    # Heuristic to find the response text
    response_text = None
    if isinstance(output_data, dict):
        # 0. SACP Top-level 'message' check (Standard Agent Communication Protocol)
        if "message" in output_data and isinstance(output_data["message"], str):
             response_text = output_data["message"]

        # 1. Try nested data fields if top-level SACP message not found
        if not response_text:
            data_dict = output_data.get("data")
            if isinstance(data_dict, dict):
                # Prioritize 'message' (final human readable answer)
                if "message" in data_dict and isinstance(data_dict["message"], str):
                    response_text = data_dict["message"]
                # Then 'result' (structured outcome)
                elif "result" in data_dict and isinstance(data_dict["result"], str):
                    response_text = data_dict["result"]
                # Fallback to 'raw_output' (if parsing failed or no structured answer)
                elif "raw_output" in data_dict and isinstance(data_dict["raw_output"], str):
                    response_text = data_dict["raw_output"]

        # 2. Try top-level common fields if nested lookup failed
        if not response_text:
            # Prefer 'output', 'response', 'text', 'answer', 'content'
            for key in ['output', 'response', 'text', 'answer', 'content']:
                if key in output_data and isinstance(output_data[key], str):
                    val = output_data[key]
                    # Check if the string itself resembles a dict/json
                    # Fix precedence: check startswith AND (contains keywords)
                    if isinstance(val, str) and val.strip().startswith("{") and ("result" in val or "message" in val or "thought" in val):
                        try:
                            # Try to clean potential python dict string (single quotes) or json (double quotes)
                            # Use literal_eval for python-style dicts (common in logs/repr)
                            parsed = ast.literal_eval(val) if "'" in val else json.loads(val)
                            
                            if isinstance(parsed, dict):
                                # Extract message > result > raw content
                                if "message" in parsed and isinstance(parsed["message"], str) and parsed["message"].strip():
                                    response_text = parsed["message"]
                                    break
                                if "result" in parsed and isinstance(parsed["result"], str) and parsed["result"].strip():
                                    response_text = parsed["result"]
                                    break
                                # If only thought is present, maybe show it? Or look for other fields.
                                # For now, if we found a dict but no message/result, we might want to keep looking or use the raw string.
                        except Exception:
                            pass # Not parseable, treat as plain text
                    
                    response_text = val
                    break
        
        # 3. Fallback strategies
        if not response_text:
            # If only one key, take it
            if len(output_data) == 1:
                response_text = str(list(output_data.values())[0])
            else:
                response_text = str(output_data) # Fallback to JSON string
    else:
        response_text = str(output_data)
    return response_text


def awaiting_approval_message(execution: Any) -> Dict[str, Any]:
    """Content and metadata of the reply that says a run waits for approval."""
    approvals = []
    for key, result in (execution.node_results or {}).items():
        if key.startswith("__") or not isinstance(result, dict):
            continue
        if result.get("awaiting_approval") and isinstance(result.get("approval"), dict):
            approvals.append(result["approval"])
    return {
        "content": (
            f"Waiting for {describe_waiting(approvals)}. Someone with permission to approve "
            "has to respond on the Approvals page; the answer appears here afterwards."
        ),
        "message_metadata": {
            "awaiting_approval": True,
            "approvals": approvals,
            "chain_execution_id": str(execution.id),
        },
    }


def chat_reply(execution: Any) -> Tuple[str, Dict[str, Any]]:
    """Content and metadata of the chat message for a chain run in its current state."""
    status = str(getattr(execution.status, "value", execution.status))
    if status == "awaiting_approval":
        waiting = awaiting_approval_message(execution)
        content, metadata = waiting["content"], waiting["message_metadata"]
    elif status == "completed":
        content, metadata = response_text_from_output(execution.output_data or {}), {}
    elif status == "blocked":
        content = f"This request was blocked by guardrails. {execution.error_message or ''}".strip()
        metadata = {"error": True, "blocked": True}
    elif status == "cancelled":
        content, metadata = execution.error_message or "This request was stopped.", {"rejected": True}
    else:
        content = f"Error executing request: {execution.error_message or status}"
        metadata = {"error": True}
    return content, metadata


async def interrupted_reply(session: AsyncSession, run_id: Any, session_id: uuid.UUID) -> ChatMessage:
    """The chat's reply when its request stopped following the run: someone cancelled
    the run, or another backend process carries it on and posts the answer."""
    answer = (await session.execute(
        select(ChatMessage)
        .where(ChatMessage.execution_id == run_id, ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at.desc())
    )).scalars().first()
    if answer is not None:
        return answer
    execution = await session.get(ChainExecution, run_id, populate_existing=True)
    status = str(getattr(execution.status, "value", execution.status))
    if status in ("pending", "running"):
        content, metadata = "This request is taking longer than expected. The answer appears here once it is done.", {}
    else:
        content, metadata = chat_reply(execution)
    message = ChatMessage(
        session_id=session_id,
        role=MessageRole.ASSISTANT,
        content=content,
        execution_id=run_id,
        message_metadata=metadata,
    )
    session.add(message)
    await session.commit()
    await session.refresh(message)
    return message


async def post_chat_followup(session: AsyncSession, execution: Any,
                             chat_session_id: Any = None) -> Optional[ChatMessage]:
    """When a chain finishes after its chat request ended (it paused for approval, or the
    backend restarted), post its reply to the chat it came from.

    ``chat_session_id`` is for a restart before the chat got any reply that names the run.
    """
    rows = await session.execute(
        select(ChatMessage)
        .where(ChatMessage.execution_id == execution.id)
        .order_by(ChatMessage.created_at.desc())
    )
    previous = rows.scalars().first()
    if previous is not None:
        session_id = previous.session_id
    elif chat_session_id:
        session_id = uuid.UUID(str(chat_session_id))
        if await session.get(ChatSession, session_id) is None:
            return None  # deleted meanwhile
    else:
        return None
    content, metadata = chat_reply(execution)
    message = ChatMessage(
        session_id=session_id,
        role=MessageRole.ASSISTANT,
        content=content,
        execution_id=execution.id,
        message_metadata=metadata,
    )
    session.add(message)
    await session.commit()
    return message
