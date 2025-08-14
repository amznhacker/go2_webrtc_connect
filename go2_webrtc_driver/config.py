"""Configuration management for Go2 WebRTC driver."""

import os
import json
import logging
from typing import Dict, Any, Optional
from dataclasses import dataclass, asdict
from pathlib import Path

@dataclass
class ConnectionConfig:
    """Connection configuration parameters."""
    timeout: float = 30.0
    retry_attempts: int = 3
    retry_delay: float = 1.0
    heartbeat_interval: float = 5.0
    ice_gathering_timeout: float = 10.0

@dataclass
class LoggingConfig:
    """Logging configuration parameters."""
    level: str = "INFO"
    format: str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    file_path: Optional[str] = None
    max_bytes: int = 10 * 1024 * 1024  # 10MB
    backup_count: int = 5

@dataclass
class PerformanceConfig:
    """Performance optimization parameters."""
    frame_buffer_size: int = 10
    audio_buffer_size: int = 1024
    video_buffer_size: int = 5
    compression_enabled: bool = True
    connection_pool_size: int = 5

@dataclass
class Go2Config:
    """Main configuration class."""
    connection: ConnectionConfig = ConnectionConfig()
    logging: LoggingConfig = LoggingConfig()
    performance: PerformanceConfig = PerformanceConfig()

class ConfigManager:
    """Configuration manager with file-based persistence."""
    
    def __init__(self, config_path: Optional[str] = None):
        self.config_path = Path(config_path or self._get_default_config_path())
        self._config = Go2Config()
        self.load()
    
    def _get_default_config_path(self) -> str:
        """Get default configuration file path."""
        home = Path.home()
        config_dir = home / ".go2_webrtc"
        config_dir.mkdir(exist_ok=True)
        return str(config_dir / "config.json")
    
    def load(self) -> None:
        """Load configuration from file."""
        try:
            if self.config_path.exists():
                with open(self.config_path, 'r') as f:
                    data = json.load(f)
                    self._config = self._dict_to_config(data)
        except Exception as e:
            logging.warning(f"Failed to load config from {self.config_path}: {e}")
    
    def save(self) -> None:
        """Save configuration to file."""
        try:
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.config_path, 'w') as f:
                json.dump(asdict(self._config), f, indent=2)
        except Exception as e:
            logging.error(f"Failed to save config to {self.config_path}: {e}")
    
    def _dict_to_config(self, data: Dict[str, Any]) -> Go2Config:
        """Convert dictionary to config object."""
        return Go2Config(
            connection=ConnectionConfig(**data.get('connection', {})),
            logging=LoggingConfig(**data.get('logging', {})),
            performance=PerformanceConfig(**data.get('performance', {}))
        )
    
    @property
    def config(self) -> Go2Config:
        """Get current configuration."""
        return self._config
    
    def update(self, **kwargs) -> None:
        """Update configuration parameters."""
        for key, value in kwargs.items():
            if hasattr(self._config, key):
                setattr(self._config, key, value)
        self.save()

# Global config instance
_config_manager = None

def get_config() -> Go2Config:
    """Get global configuration instance."""
    global _config_manager
    if _config_manager is None:
        _config_manager = ConfigManager()
    return _config_manager.config

def get_config_manager() -> ConfigManager:
    """Get global configuration manager instance."""
    global _config_manager
    if _config_manager is None:
        _config_manager = ConfigManager()
    return _config_manager