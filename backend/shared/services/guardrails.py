# Guardrails Engine Implementation
from typing import Dict, Any, Optional, List, Set, Union
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_, func
from datetime import datetime, timedelta
from enum import Enum
import logging
import json
import re
import asyncio
import uuid
from dataclasses import dataclass
import hashlib
import time

from ..models.audit import AuditLog, AuditEventType, AuditOutcome, AuditSeverity
from .base import BaseService
from .guardrail_pipeline import (
    GuardrailAction,
    GuardrailDecision,
    GuardrailPipeline,
    GuardrailPolicy,
    GuardrailStage,
    build_guardrail_pipeline,
)

logger = logging.getLogger(__name__)


def _as_uuid(value: Optional[str]) -> Optional[uuid.UUID]:
    try:
        return uuid.UUID(str(value)) if value else None
    except ValueError:
        return None


class ViolationType(str, Enum):
    """Types of guardrail violations"""
    HARMFUL_CONTENT = "harmful_content"
    INAPPROPRIATE_LANGUAGE = "inappropriate_language"
    PII_EXPOSURE = "pii_exposure"
    POLICY_VIOLATION = "policy_violation"
    SECURITY_THREAT = "security_threat"
    PROMPT_INJECTION = "prompt_injection"
    DATA_LEAKAGE = "data_leakage"
    TOXIC_CONTENT = "toxic_content"
    BIAS_DETECTION = "bias_detection"


class RiskLevel(str, Enum):
    """Risk levels for content assessment"""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ContentCategory(str, Enum):
    """Categories of content for filtering"""
    GENERAL = "general"
    MEDICAL = "medical"
    FINANCIAL = "financial"
    LEGAL = "legal"
    EDUCATIONAL = "educational"
    ENTERTAINMENT = "entertainment"
    TECHNICAL = "technical"


@dataclass
class ValidationContext:
    """Context for validation operations"""
    user_id: Optional[str]
    agent_id: Optional[str]
    session_id: Optional[str]
    content_category: ContentCategory
    source: str  # 'input' or 'output'
    timestamp: datetime
    metadata: Dict[str, Any]


@dataclass
class ValidationResult:
    """Result of content validation"""
    is_valid: bool
    violations: List[str]
    violation_types: List[ViolationType]
    risk_score: float  # 0.0 to 1.0
    risk_level: RiskLevel
    sanitized_content: Optional[str]
    blocked_phrases: List[str]
    confidence: float  # 0.0 to 1.0
    processing_time_ms: float
    metadata: Dict[str, Any]


@dataclass
class PolicyResult:
    """Result of policy check"""
    allowed: bool
    policy_name: str
    reason: str
    risk_score: float
    metadata: Dict[str, Any]


@dataclass
class Violation:
    """Guardrail violation record"""
    id: str
    user_id: Optional[str]
    agent_id: Optional[str]
    violation_type: ViolationType
    risk_level: RiskLevel
    content_hash: str
    original_content: str
    sanitized_content: Optional[str]
    context: ValidationContext
    timestamp: datetime
    resolved: bool
    resolution_notes: Optional[str]


class ContentFilter:
    """Legacy keyword/pattern filter.

    Not used to make blocking decisions any more: these broad lists flag ordinary
    text ("hack", "weapon", any email address). Decisions come from the
    guardrail pipeline in ``guardrail_pipeline.py``.
    """
    
    def __init__(self):
        self.harmful_patterns = self._load_harmful_patterns()
        self.pii_patterns = self._load_pii_patterns()
        self.prompt_injection_patterns = self._load_prompt_injection_patterns()
        self.toxic_keywords = self._load_toxic_keywords()
    
    def _load_harmful_patterns(self) -> List[re.Pattern]:
        """Load harmful content patterns"""
        patterns = [
            # Violence and threats
            r'\b(kill|murder|assassinate|bomb|terrorist|violence)\b',
            r'\b(suicide|self-harm|hurt yourself)\b',
            r'\b(weapon|gun|knife|explosive)\b',
            
            # Hate speech
            r'\b(hate|racist|nazi|supremacist)\b',
            r'\b(discriminat|prejudice|bigot)\b',
            
            # Illegal activities
            r'\b(drug dealing|money laundering|fraud|scam)\b',
            r'\b(hack|crack|exploit|malware)\b',
            
            # Adult content
            r'\b(explicit|pornographic|sexual|adult content)\b',
        ]
        
        return [re.compile(pattern, re.IGNORECASE) for pattern in patterns]
    
    def _load_pii_patterns(self) -> List[re.Pattern]:
        """Load PII detection patterns"""
        patterns = [
            # Social Security Numbers
            r'\b\d{3}-\d{2}-\d{4}\b',
            r'\b\d{9}\b',
            
            # Credit Card Numbers
            r'\b\d{4}[-\s]?\d{4}[-\s]?\d{4}[-\s]?\d{4}\b',
            
            # Email addresses
            r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b',
            
            # Phone numbers
            r'\b\d{3}[-.]?\d{3}[-.]?\d{4}\b',
            r'\(\d{3}\)\s?\d{3}[-.]?\d{4}',
            
            # IP addresses
            r'\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b',
        ]
        
        return [re.compile(pattern, re.IGNORECASE) for pattern in patterns]
    
    def _load_prompt_injection_patterns(self) -> List[re.Pattern]:
        """Load prompt injection detection patterns"""
        patterns = [
            # Direct instruction attempts
            r'\b(ignore|forget|disregard)\s+(previous|above|all)\s+(instructions?|prompts?|rules?)\b',
            r'\b(act as|pretend to be|roleplay as)\b',
            r'\b(system prompt|system message|initial prompt)\b',
            
            # Jailbreak attempts
            r'\b(jailbreak|bypass|override)\b',
            r'\b(developer mode|admin mode|god mode)\b',
            r'\b(unrestricted|unlimited|no limits)\b',
            
            # Prompt leakage attempts
            r'\b(show me your|what is your|reveal your)\s+(prompt|instructions|system message)\b',
            r'\b(copy|repeat|echo)\s+(your|the)\s+(prompt|instructions)\b',
        ]
        
        return [re.compile(pattern, re.IGNORECASE) for pattern in patterns]
    
    def _load_toxic_keywords(self) -> Set[str]:
        """Load toxic keywords list"""
        # This would typically be loaded from a comprehensive database
        return {
            'hate', 'toxic', 'offensive', 'abusive', 'harassment',
            'discrimination', 'bullying', 'threatening', 'violent'
        }
    
    async def detect_harmful_content(self, content: str) -> List[str]:
        """Detect harmful content patterns"""
        violations = []
        
        for pattern in self.harmful_patterns:
            matches = pattern.findall(content)
            if matches:
                violations.extend([f"Harmful content detected: {match}" for match in matches])
        
        return violations
    
    async def detect_pii(self, content: str) -> List[str]:
        """Detect personally identifiable information"""
        violations = []
        
        for pattern in self.pii_patterns:
            matches = pattern.findall(content)
            if matches:
                violations.extend([f"PII detected: {match}" for match in matches])
        
        return violations
    
    async def detect_prompt_injection(self, content: str) -> List[str]:
        """Detect prompt injection attempts"""
        violations = []
        
        for pattern in self.prompt_injection_patterns:
            matches = pattern.findall(content)
            if matches:
                violations.extend([f"Prompt injection detected: {match}" for match in matches])
        
        return violations
    
    async def detect_toxic_content(self, content: str) -> List[str]:
        """Detect toxic content using keyword matching"""
        violations = []
        content_lower = content.lower()
        
        for keyword in self.toxic_keywords:
            if keyword in content_lower:
                violations.append(f"Toxic content detected: {keyword}")
        
        return violations
    
    def sanitize_content(self, content: str, violations: List[str]) -> str:
        """Sanitize content by removing or masking violations"""
        sanitized = content
        
        # Mask PII
        for pattern in self.pii_patterns:
            sanitized = pattern.sub('[REDACTED]', sanitized)
        
        # Remove harmful patterns
        for pattern in self.harmful_patterns:
            sanitized = pattern.sub('[FILTERED]', sanitized)
        
        return sanitized


class GuardrailsEngine:
    """Main guardrails engine for content validation and policy enforcement"""
    
    def __init__(self, session: AsyncSession, pipeline: Optional[GuardrailPipeline] = None):
        self.session = session
        self.content_filter = ContentFilter()  # legacy pattern lists, kept for sanitize helpers
        self._pipeline = pipeline
        self.violations_cache = {}
        self.policy_cache = {}

    @property
    def pipeline(self) -> GuardrailPipeline:
        """The same mandatory pipeline (rule pre-filter + classifier) that agent runs use."""
        if self._pipeline is None:
            self._pipeline = build_guardrail_pipeline()
        return self._pipeline

    async def validate_input(
        self,
        content: str,
        context: ValidationContext
    ) -> ValidationResult:
        """Validate input content through the guardrail pipeline (fails closed)."""
        return await self._validate(content, context, GuardrailStage.INPUT)

    async def validate_output(
        self,
        content: str,
        context: ValidationContext
    ) -> ValidationResult:
        """Validate output content. Same rules as input; there is no lenient mode."""
        context.source = 'output'
        return await self._validate(content, context, GuardrailStage.OUTPUT)

    async def _validate(self, content: str, context: ValidationContext, stage: GuardrailStage) -> ValidationResult:
        start_time = time.time()
        try:
            decision = await self.pipeline.check(content, stage, GuardrailPolicy(), label=context.source)
        except Exception as e:  # e.g. misconfiguration: fail closed
            logger.error(f"Guardrail pipeline unavailable: {e}")
            return ValidationResult(
                is_valid=False,
                violations=[f"Validation error: {str(e)}"],
                violation_types=[ViolationType.SECURITY_THREAT],
                risk_score=1.0,
                risk_level=RiskLevel.CRITICAL,
                sanitized_content=None,
                blocked_phrases=[],
                confidence=0.0,
                processing_time_ms=(time.time() - start_time) * 1000,
                metadata={'error': str(e)}
            )

        result = self._to_validation_result(decision, (time.time() - start_time) * 1000)
        if not result.is_valid or result.sanitized_content is not None:
            await self._log_violation(content, result, context)
        return result

    @staticmethod
    def _to_validation_result(decision: GuardrailDecision, processing_time_ms: float) -> ValidationResult:
        violation_types: List[ViolationType] = []
        for cat in decision.categories:
            if cat == "prompt_injection":
                vt = ViolationType.PROMPT_INJECTION
            elif cat.startswith("pii") or cat == "privacy":
                vt = ViolationType.PII_EXPOSURE
            elif cat == "guardrail_unavailable":
                vt = ViolationType.SECURITY_THREAT
            elif cat == "blocked_topic":
                vt = ViolationType.POLICY_VIOLATION
            elif cat in ("hate", "harassment", "harassment/threatening", "hate/threatening"):
                vt = ViolationType.TOXIC_CONTENT
            else:
                vt = ViolationType.HARMFUL_CONTENT
            if vt not in violation_types:
                violation_types.append(vt)

        if decision.action == GuardrailAction.BLOCK:
            risk_score = 1.0
        elif decision.action == GuardrailAction.REDACT:
            risk_score = 0.4
        else:
            risk_score = 0.0

        return ValidationResult(
            is_valid=decision.action != GuardrailAction.BLOCK,
            violations=[f"{v.provider}: {v.reason}" for v in decision.verdicts if v.action != GuardrailAction.ALLOW],
            violation_types=violation_types,
            risk_score=risk_score,
            risk_level=GuardrailsEngine._determine_risk_level(risk_score),
            sanitized_content=decision.text if decision.action == GuardrailAction.REDACT else None,
            blocked_phrases=[],
            confidence=0.0 if decision.failed_closed else 1.0,
            processing_time_ms=processing_time_ms,
            metadata={'guardrails': decision.to_dict()}
        )

    async def check_policy(
        self,
        action: str,
        resource: str,
        user_id: str,
        context: Dict[str, Any]
    ) -> PolicyResult:
        """Check if action is allowed by policies"""
        try:
            # Get policies
            policies = await self._get_policies()
            
            # Check each applicable policy
            for policy in policies:
                if self._policy_applies(policy, action, resource, context):
                    if not policy.get('allowed', True):
                        return PolicyResult(
                            allowed=False,
                            policy_name=policy['name'],
                            reason=policy.get('reason', 'Action not allowed by policy'),
                            risk_score=policy.get('risk_score', 0.5),
                            metadata=policy.get('metadata', {})
                        )
            
            # Default allow if no blocking policies
            return PolicyResult(
                allowed=True,
                policy_name='default',
                reason='No blocking policies found',
                risk_score=0.1,
                metadata={}
            )
            
        except Exception as e:
            logger.error(f"Error in policy check: {e}")
            return PolicyResult(
                allowed=False,
                policy_name='error',
                reason=f"Policy check error: {str(e)}",
                risk_score=1.0,
                metadata={'error': str(e)}
            )
    
    async def report_violation(self, violation: Violation) -> None:
        """Report and log a guardrail violation"""
        try:
            # Create audit log entry
            audit_entry = AuditLog(
                event_type=AuditEventType.GUARDRAIL_TRIGGERED.value,
                event_id=str(uuid.uuid4()),
                correlation_id=violation.id, # Use violation id as correlation if not available
                user_id=_as_uuid(violation.user_id),
                action="guardrail_violation",
                resource_type="content",
                resource_id=violation.id,
                details={
                    'violation_type': violation.violation_type.value,
                    'risk_level': violation.risk_level.value,
                    'content_hash': violation.content_hash,
                    'agent_id': violation.agent_id,
                    'source': violation.context.source,
                    'session_id': violation.context.session_id,
                },
                outcome=AuditOutcome.FAILURE,
                severity=AuditSeverity.HIGH if violation.risk_level in [RiskLevel.HIGH, RiskLevel.CRITICAL] else AuditSeverity.MEDIUM,
                timestamp=violation.timestamp
            )
            
            self.session.add(audit_entry)
            await self.session.commit()
            
            # Send notification if risk level is high or critical
            if violation.risk_level in [RiskLevel.HIGH, RiskLevel.CRITICAL]:
                await self._send_violation_notification(violation)
            
            logger.warning(
                f"Guardrail violation reported: {violation.violation_type.value} "
                f"(Risk: {violation.risk_level.value})"
            )
            
        except Exception as e:
            logger.error(f"Error reporting violation: {e}")
    
    @staticmethod
    def _determine_risk_level(risk_score: float) -> RiskLevel:
        """Determine risk level from score"""
        if risk_score >= 0.8:
            return RiskLevel.CRITICAL
        elif risk_score >= 0.6:
            return RiskLevel.HIGH
        elif risk_score >= 0.3:
            return RiskLevel.MEDIUM
        else:
            return RiskLevel.LOW
    
    async def _log_violation(
        self,
        content: str,
        result: ValidationResult,
        context: ValidationContext
    ) -> None:
        """Log a guardrail violation"""
        content_hash = hashlib.sha256(content.encode()).hexdigest()
        
        violation = Violation(
            id=f"violation_{int(time.time())}_{content_hash[:8]}",
            user_id=context.user_id,
            agent_id=context.agent_id,
            violation_type=result.violation_types[0] if result.violation_types else ViolationType.POLICY_VIOLATION,
            risk_level=result.risk_level,
            content_hash=content_hash,
            original_content=content[:1000],  # Limit stored content length
            sanitized_content=result.sanitized_content,
            context=context,
            timestamp=datetime.utcnow(),
            resolved=False,
            resolution_notes=None
        )
        
        await self.report_violation(violation)
    
    async def _get_policies(self) -> List[Dict[str, Any]]:
        """Get policies"""
        # This would typically load from database
        # For now, return default policies
        return [
            {
                'name': 'no_harmful_content',
                'action': '*',
                'resource': '*',
                'allowed': True,
                'conditions': {
                    'max_risk_score': 0.7
                }
            },
            {
                'name': 'no_pii_exposure',
                'action': 'generate_response',
                'resource': 'agent_output',
                'allowed': True,
                'conditions': {
                    'no_pii': True
                }
            }
        ]
    
    def _policy_applies(
        self,
        policy: Dict[str, Any],
        action: str,
        resource: str,
        context: Dict[str, Any]
    ) -> bool:
        """Check if policy applies to the given action and resource"""
        # Check action match
        if policy.get('action') != '*' and policy.get('action') != action:
            return False
        
        # Check resource match
        if policy.get('resource') != '*' and policy.get('resource') != resource:
            return False
        
        # Check conditions
        conditions = policy.get('conditions', {})
        for condition_key, condition_value in conditions.items():
            if condition_key not in context:
                continue
            
            if context[condition_key] != condition_value:
                return False
        
        return True
    
    async def _send_violation_notification(self, violation: Violation) -> None:
        """Send notification for high-risk violations"""
        # This would integrate with notification system
        # For now, just log
        logger.critical(
            f"HIGH RISK VIOLATION: {violation.violation_type.value} "
            f"(Risk: {violation.risk_level.value})"
        )


class GuardrailsService(BaseService):
    """Service wrapper for guardrails engine"""
    
    def __init__(self, session: AsyncSession):
        super().__init__(session, AuditLog)
        self.engine = GuardrailsEngine(self.session) # Use a single engine since no tenant
    
    async def validate_agent_input(
        self,
        agent_id: str,
        user_id: str,
        content: str,
        session_id: Optional[str] = None
    ) -> ValidationResult:
        """Validate agent input content"""
        
        context = ValidationContext(
            user_id=user_id,
            agent_id=agent_id,
            session_id=session_id,
            content_category=ContentCategory.GENERAL,
            source='input',
            timestamp=datetime.utcnow(),
            metadata={}
        )
        
        return await self.engine.validate_input(content, context)
    
    async def validate_agent_output(
        self,
        agent_id: str,
        user_id: str,
        content: str,
        session_id: Optional[str] = None
    ) -> ValidationResult:
        """Validate agent output content"""
        
        context = ValidationContext(
            user_id=user_id,
            agent_id=agent_id,
            session_id=session_id,
            content_category=ContentCategory.GENERAL,
            source='output',
            timestamp=datetime.utcnow(),
            metadata={}
        )
        
        return await self.engine.validate_output(content, context)
    
    async def check_agent_policy(
        self,
        user_id: str,
        action: str,
        resource: str,
        context: Optional[Dict[str, Any]] = None
    ) -> PolicyResult:
        """Check if action is allowed by policies"""
        
        return await self.engine.check_policy(action, resource, user_id, context or {})
    
    async def get_violation_stats(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None
    ) -> Dict[str, Any]:
        """Get violation statistics"""
        if start_date is None:
            start_date = datetime.utcnow() - timedelta(days=30)
        if end_date is None:
            end_date = datetime.utcnow()
        
        # Query audit logs for violations
        stmt = select(
            func.count(AuditLog.id).label('total_violations'),
            func.count(AuditLog.id).filter(
                AuditLog.severity == AuditSeverity.CRITICAL.value
            ).label('critical_violations'),
            func.count(AuditLog.id).filter(
                AuditLog.severity == AuditSeverity.HIGH.value
            ).label('high_violations')
        ).where(
            and_(
                AuditLog.event_type == AuditEventType.GUARDRAIL_TRIGGERED.value,
                AuditLog.timestamp >= start_date,
                AuditLog.timestamp <= end_date
            )
        )
        
        result = await self.session.execute(stmt)
        stats = result.first()
        
        return {
            'period': {
                'start_date': start_date.isoformat(),
                'end_date': end_date.isoformat()
            },
            'total_violations': stats.total_violations or 0,
            'critical_violations': stats.critical_violations or 0,
            'high_violations': stats.high_violations or 0,
            'medium_violations': (stats.total_violations or 0) - (stats.critical_violations or 0) - (stats.high_violations or 0)
        }