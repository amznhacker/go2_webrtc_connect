import sys
import os

# Get the absolute path of the 'go2_webrtc_driver' directory
current_dir = os.path.dirname(os.path.abspath(__file__))

# Build absolute path to 'libs' directory
libs_path = os.path.abspath(os.path.join(current_dir, '..', 'libs'))

# Add aiortc and aioice directories to sys.path
# sys.path.insert(0, os.path.join(libs_path, 'aiortc', 'src'))
sys.path.insert(0, os.path.join(libs_path, 'aioice', 'src'))

# Import main classes for easy access
from .webrtc_driver import Go2WebRTCConnection
from .constants import WebRTCConnectionMethod, SPORT_CMD, RTC_TOPIC
from .connection_manager import get_connection_manager, ConnectionInfo
from .command_queue import CommandQueue, CommandRecorder
from .state_manager import StateManager, RobotMode
from .config import get_config, get_config_manager
from .logger import get_logger
from .exceptions import (
    Go2WebRTCError,
    ConnectionError,
    AuthenticationError,
    TimeoutError,
    ValidationError,
    DeviceNotFoundError,
    CommandError,
    StreamError
)

__version__ = "2.0.0"
__all__ = [
    # Core classes
    "Go2WebRTCConnection",
    "WebRTCConnectionMethod",
    
    # Enhanced features
    "get_connection_manager",
    "ConnectionInfo",
    "CommandQueue",
    "CommandRecorder",
    "StateManager",
    "RobotMode",
    
    # Configuration and logging
    "get_config",
    "get_config_manager",
    "get_logger",
    
    # Constants
    "SPORT_CMD",
    "RTC_TOPIC",
    
    # Exceptions
    "Go2WebRTCError",
    "ConnectionError",
    "AuthenticationError",
    "TimeoutError",
    "ValidationError",
    "DeviceNotFoundError",
    "CommandError",
    "StreamError",
]