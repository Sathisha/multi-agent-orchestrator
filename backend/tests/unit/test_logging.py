"""Unit tests for logging configuration."""

import logging
import sys
import os
import pytest
import structlog

# Add the parent directory to Python path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from shared.logging.config import configure_logging, get_logger, add_service_context


def test_configure_logging_development():
    """Test logging configuration for development environment."""
    configure_logging(
        log_level="DEBUG",
        service_name="test-service",
        environment="development"
    )
    
    logger = get_logger("test")
    assert logger is not None
    
    # Test that we can log without errors
    logger.info("Test message", extra_field="test_value")


def test_configure_logging_production():
    """Test logging configuration for production environment."""
    configure_logging(
        log_level="INFO",
        service_name="test-service",
        environment="production"
    )
    
    logger = get_logger("test")
    assert logger is not None
    
    # Test that we can log without errors
    logger.info("Test message", extra_field="test_value")


def test_add_service_context():
    """Test service context processor."""
    processor = add_service_context("test-service", "test-env")
    
    event_dict = {"message": "test"}
    result = processor(None, None, event_dict)
    
    assert result["service"] == "test-service"
    assert result["environment"] == "test-env"
    assert result["message"] == "test"


def test_get_logger():
    """Test logger creation."""
    logger = get_logger("test.module")
    assert logger is not None
    
    # Test that logger has expected methods
    assert hasattr(logger, "info")
    assert hasattr(logger, "error")
    assert hasattr(logger, "debug")
    assert hasattr(logger, "warning")

def test_structured_logging_falls_back_to_console_when_log_dir_unwritable(tmp_path):
    """Outside the container /app/logs may not be writable; startup must not crash."""
    from shared.logging.structured_logging import setup_structured_logging

    blocker = tmp_path / "not_a_dir"
    blocker.write_text("x")  # a file where the log directory should be
    setup_structured_logging(log_file_path=str(blocker / "logs" / "app.log"))
    assert not any(
        isinstance(h, logging.FileHandler) for h in logging.getLogger().handlers
    )


def test_structured_logging_honours_log_file_path_env(tmp_path, monkeypatch):
    from shared.logging.structured_logging import setup_structured_logging

    log_file = tmp_path / "logs" / "app.log"
    monkeypatch.setenv("LOG_FILE_PATH", str(log_file))
    setup_structured_logging()
    assert log_file.parent.is_dir()
