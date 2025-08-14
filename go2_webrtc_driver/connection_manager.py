"""Connection manager with pooling and async context management."""

import asyncio
from typing import Dict, Optional, List, AsyncContextManager
from contextlib import asynccontextmanager
from dataclasses import dataclass
from .webrtc_driver import Go2WebRTCConnection
from .constants import WebRTCConnectionMethod
from .config import get_config
from .logger import get_logger
from .exceptions import ConnectionError, TimeoutError

logger = get_logger(__name__)

@dataclass
class ConnectionInfo:
    """Connection information."""
    method: WebRTCConnectionMethod
    ip: Optional[str] = None
    serial_number: Optional[str] = None
    username: Optional[str] = None
    password: Optional[str] = None

class ConnectionPool:
    """WebRTC connection pool for reusing connections."""
    
    def __init__(self, max_size: int = 5):
        self.max_size = max_size
        self._pool: Dict[str, List[Go2WebRTCConnection]] = {}
        self._active: Dict[str, List[Go2WebRTCConnection]] = {}
        self._lock = asyncio.Lock()
    
    def _get_key(self, info: ConnectionInfo) -> str:
        """Generate unique key for connection info."""
        return f"{info.method.value}:{info.ip or info.serial_number}"
    
    async def get_connection(self, info: ConnectionInfo) -> Go2WebRTCConnection:
        """Get connection from pool or create new one."""
        async with self._lock:
            key = self._get_key(info)
            
            # Try to get from pool
            if key in self._pool and self._pool[key]:
                conn = self._pool[key].pop()
                if key not in self._active:
                    self._active[key] = []
                self._active[key].append(conn)
                logger.debug(f"Reusing connection from pool: {key}")
                return conn
            
            # Create new connection
            conn = Go2WebRTCConnection(
                info.method,
                serialNumber=info.serial_number,
                ip=info.ip,
                username=info.username,
                password=info.password
            )
            
            if key not in self._active:
                self._active[key] = []
            self._active[key].append(conn)
            logger.debug(f"Created new connection: {key}")
            return conn
    
    async def return_connection(self, conn: Go2WebRTCConnection, info: ConnectionInfo) -> None:
        """Return connection to pool."""
        async with self._lock:
            key = self._get_key(info)
            
            # Remove from active
            if key in self._active and conn in self._active[key]:
                self._active[key].remove(conn)
            
            # Add to pool if not full and connection is healthy
            if conn.isConnected:
                if key not in self._pool:
                    self._pool[key] = []
                
                if len(self._pool[key]) < self.max_size:
                    self._pool[key].append(conn)
                    logger.debug(f"Returned connection to pool: {key}")
                else:
                    await conn.disconnect()
                    logger.debug(f"Pool full, disconnected connection: {key}")
            else:
                logger.debug(f"Connection unhealthy, not returning to pool: {key}")
    
    async def close_all(self) -> None:
        """Close all connections in pool."""
        async with self._lock:
            # Close active connections
            for connections in self._active.values():
                for conn in connections:
                    try:
                        await conn.disconnect()
                    except Exception as e:
                        logger.warning(f"Error closing active connection: {e}")
            
            # Close pooled connections
            for connections in self._pool.values():
                for conn in connections:
                    try:
                        await conn.disconnect()
                    except Exception as e:
                        logger.warning(f"Error closing pooled connection: {e}")
            
            self._pool.clear()
            self._active.clear()

class ConnectionManager:
    """Manages WebRTC connections with pooling and retry logic."""
    
    def __init__(self):
        self.pool = ConnectionPool(get_config().performance.connection_pool_size)
        self._config = get_config().connection
    
    @asynccontextmanager
    async def get_connection(self, info: ConnectionInfo) -> AsyncContextManager[Go2WebRTCConnection]:
        """Get connection with automatic cleanup."""
        conn = None
        try:
            conn = await self._connect_with_retry(info)
            yield conn
        finally:
            if conn:
                await self.pool.return_connection(conn, info)
    
    async def _connect_with_retry(self, info: ConnectionInfo) -> Go2WebRTCConnection:
        """Connect with retry logic."""
        last_error = None
        
        for attempt in range(self._config.retry_attempts):
            try:
                conn = await self.pool.get_connection(info)
                
                if not conn.isConnected:
                    await asyncio.wait_for(
                        conn.connect(),
                        timeout=self._config.timeout
                    )
                
                logger.info(f"Connected successfully on attempt {attempt + 1}")
                return conn
                
            except asyncio.TimeoutError as e:
                last_error = TimeoutError(f"Connection timeout on attempt {attempt + 1}")
                logger.warning(f"Connection attempt {attempt + 1} timed out")
            except Exception as e:
                last_error = ConnectionError(f"Connection failed on attempt {attempt + 1}: {e}")
                logger.warning(f"Connection attempt {attempt + 1} failed: {e}")
            
            if attempt < self._config.retry_attempts - 1:
                await asyncio.sleep(self._config.retry_delay * (2 ** attempt))  # Exponential backoff
        
        raise last_error or ConnectionError("All connection attempts failed")
    
    async def close(self) -> None:
        """Close connection manager and all connections."""
        await self.pool.close_all()

# Global connection manager
_connection_manager: Optional[ConnectionManager] = None

def get_connection_manager() -> ConnectionManager:
    """Get global connection manager instance."""
    global _connection_manager
    if _connection_manager is None:
        _connection_manager = ConnectionManager()
    return _connection_manager