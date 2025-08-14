"""Structured logging configuration for Go2 WebRTC driver."""

import logging
import logging.handlers
import sys
from typing import Optional
from .config import get_config

class Go2Logger:
    """Centralized logger configuration."""
    
    _instance: Optional['Go2Logger'] = None
    _initialized = False
    
    def __new__(cls) -> 'Go2Logger':
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self):
        if not self._initialized:
            self._setup_logging()
            self._initialized = True
    
    def _setup_logging(self) -> None:
        """Setup logging configuration."""
        config = get_config().logging
        
        # Create logger
        self.logger = logging.getLogger('go2_webrtc')
        self.logger.setLevel(getattr(logging, config.level.upper()))
        
        # Clear existing handlers
        self.logger.handlers.clear()
        
        # Create formatter
        formatter = logging.Formatter(config.format)
        
        # Console handler
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setFormatter(formatter)
        self.logger.addHandler(console_handler)
        
        # File handler (if specified)
        if config.file_path:
            try:
                file_handler = logging.handlers.RotatingFileHandler(
                    config.file_path,
                    maxBytes=config.max_bytes,
                    backupCount=config.backup_count
                )
                file_handler.setFormatter(formatter)
                self.logger.addHandler(file_handler)
            except Exception as e:
                self.logger.warning(f"Failed to setup file logging: {e}")
    
    def get_logger(self, name: Optional[str] = None) -> logging.Logger:
        """Get logger instance."""
        if name:
            return self.logger.getChild(name)
        return self.logger

def get_logger(name: Optional[str] = None) -> logging.Logger:
    """Get logger instance."""
    return Go2Logger().get_logger(name)