"""Custom exceptions for Go2 WebRTC driver."""

from typing import Optional, Any

class Go2WebRTCError(Exception):
    """Base exception for Go2 WebRTC driver."""
    
    def __init__(self, message: str, error_code: Optional[str] = None, details: Optional[Any] = None):
        super().__init__(message)
        self.error_code = error_code
        self.details = details

class ConnectionError(Go2WebRTCError):
    """Raised when connection fails."""
    pass

class AuthenticationError(Go2WebRTCError):
    """Raised when authentication fails."""
    pass

class TimeoutError(Go2WebRTCError):
    """Raised when operation times out."""
    pass

class ValidationError(Go2WebRTCError):
    """Raised when input validation fails."""
    pass

class DeviceNotFoundError(Go2WebRTCError):
    """Raised when device is not found."""
    pass

class CommandError(Go2WebRTCError):
    """Raised when command execution fails."""
    pass

class StreamError(Go2WebRTCError):
    """Raised when media stream error occurs."""
    pass