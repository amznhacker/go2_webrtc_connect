"""Tests for configuration management."""

import pytest
import tempfile
import json
from pathlib import Path
from go2_webrtc_driver.config import ConfigManager, Go2Config, ConnectionConfig

class TestConfigManager:
    """Test configuration manager functionality."""
    
    def test_default_config(self):
        """Test default configuration creation."""
        config = Go2Config()
        assert config.connection.timeout == 30.0
        assert config.logging.level == "INFO"
        assert config.performance.frame_buffer_size == 10
    
    def test_config_save_load(self):
        """Test configuration save and load."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            config_path = f.name
        
        try:
            # Create manager with custom path
            manager = ConfigManager(config_path)
            
            # Modify config
            manager.config.connection.timeout = 60.0
            manager.save()
            
            # Create new manager and verify load
            manager2 = ConfigManager(config_path)
            assert manager2.config.connection.timeout == 60.0
            
        finally:
            Path(config_path).unlink(missing_ok=True)
    
    def test_config_update(self):
        """Test configuration updates."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            config_path = f.name
        
        try:
            manager = ConfigManager(config_path)
            original_timeout = manager.config.connection.timeout
            
            # Update through manager
            manager.update(connection=ConnectionConfig(timeout=45.0))
            
            # Verify change
            assert manager.config.connection.timeout == 45.0
            assert manager.config.connection.timeout != original_timeout
            
        finally:
            Path(config_path).unlink(missing_ok=True)