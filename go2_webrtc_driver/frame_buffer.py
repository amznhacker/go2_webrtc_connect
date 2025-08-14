"""Frame buffering for optimized video/audio stream handling."""

import asyncio
from collections import deque
from typing import Optional, Any, Callable, Awaitable
from dataclasses import dataclass
from .config import get_config
from .logger import get_logger

logger = get_logger(__name__)

@dataclass
class Frame:
    """Frame data container."""
    data: Any
    timestamp: float
    frame_type: str  # 'video' or 'audio'

class FrameBuffer:
    """Circular buffer for frame data with overflow handling."""
    
    def __init__(self, max_size: Optional[int] = None, frame_type: str = "generic"):
        config = get_config().performance
        self.max_size = max_size or (
            config.video_buffer_size if frame_type == "video" 
            else config.audio_buffer_size if frame_type == "audio"
            else config.frame_buffer_size
        )
        self.frame_type = frame_type
        self._buffer: deque = deque(maxlen=self.max_size)
        self._lock = asyncio.Lock()
        self._not_empty = asyncio.Condition(self._lock)
        self._dropped_frames = 0
    
    async def put(self, frame: Frame) -> None:
        """Add frame to buffer."""
        async with self._not_empty:
            if len(self._buffer) >= self.max_size:
                dropped = self._buffer.popleft()
                self._dropped_frames += 1
                if self._dropped_frames % 10 == 0:  # Log every 10th drop
                    logger.warning(f"Dropped {self._dropped_frames} {self.frame_type} frames due to buffer overflow")
            
            self._buffer.append(frame)
            self._not_empty.notify()
    
    async def get(self, timeout: Optional[float] = None) -> Optional[Frame]:
        """Get frame from buffer with optional timeout."""
        async with self._not_empty:
            if not self._buffer:
                try:
                    await asyncio.wait_for(
                        self._not_empty.wait(), 
                        timeout=timeout
                    )
                except asyncio.TimeoutError:
                    return None
            
            return self._buffer.popleft() if self._buffer else None
    
    async def get_latest(self) -> Optional[Frame]:
        """Get the most recent frame, discarding older ones."""
        async with self._lock:
            if not self._buffer:
                return None
            
            # Keep only the latest frame
            latest = self._buffer[-1]
            self._buffer.clear()
            return latest
    
    def size(self) -> int:
        """Get current buffer size."""
        return len(self._buffer)
    
    def is_empty(self) -> bool:
        """Check if buffer is empty."""
        return len(self._buffer) == 0
    
    def clear(self) -> None:
        """Clear all frames from buffer."""
        self._buffer.clear()
        self._dropped_frames = 0
    
    @property
    def dropped_frames(self) -> int:
        """Get number of dropped frames."""
        return self._dropped_frames

class StreamProcessor:
    """Process streams with buffering and callback support."""
    
    def __init__(self, frame_type: str, buffer_size: Optional[int] = None):
        self.frame_type = frame_type
        self.buffer = FrameBuffer(buffer_size, frame_type)
        self._callbacks: list[Callable[[Frame], Awaitable[None]]] = []
        self._processing = False
        self._process_task: Optional[asyncio.Task] = None
    
    def add_callback(self, callback: Callable[[Frame], Awaitable[None]]) -> None:
        """Add frame processing callback."""
        self._callbacks.append(callback)
    
    def remove_callback(self, callback: Callable[[Frame], Awaitable[None]]) -> None:
        """Remove frame processing callback."""
        if callback in self._callbacks:
            self._callbacks.remove(callback)
    
    async def start_processing(self) -> None:
        """Start frame processing loop."""
        if self._processing:
            return
        
        self._processing = True
        self._process_task = asyncio.create_task(self._process_loop())
        logger.info(f"Started {self.frame_type} stream processing")
    
    async def stop_processing(self) -> None:
        """Stop frame processing loop."""
        self._processing = False
        if self._process_task:
            self._process_task.cancel()
            try:
                await self._process_task
            except asyncio.CancelledError:
                pass
        logger.info(f"Stopped {self.frame_type} stream processing")
    
    async def _process_loop(self) -> None:
        """Main processing loop."""
        while self._processing:
            try:
                frame = await self.buffer.get(timeout=1.0)
                if frame:
                    await self._process_frame(frame)
            except Exception as e:
                logger.error(f"Error processing {self.frame_type} frame: {e}")
    
    async def _process_frame(self, frame: Frame) -> None:
        """Process single frame with all callbacks."""
        for callback in self._callbacks:
            try:
                await callback(frame)
            except Exception as e:
                logger.error(f"Error in {self.frame_type} callback: {e}")
    
    async def add_frame(self, data: Any, timestamp: float) -> None:
        """Add frame to processing queue."""
        frame = Frame(data=data, timestamp=timestamp, frame_type=self.frame_type)
        await self.buffer.put(frame)