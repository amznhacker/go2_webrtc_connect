"""Command queue system for batch operations and recording/playback."""

import asyncio
import json
import time
from typing import List, Dict, Any, Optional, Callable, Union
from dataclasses import dataclass, asdict
from enum import Enum
from pathlib import Path
from .constants import RTC_TOPIC, SPORT_CMD
from .logger import get_logger

logger = get_logger(__name__)

class CommandType(Enum):
    """Types of robot commands."""
    SPORT = "sport"
    MOTION_SWITCH = "motion_switch"
    AUDIO = "audio"
    CUSTOM = "custom"
    DELAY = "delay"

@dataclass
class Command:
    """Individual robot command."""
    type: CommandType
    topic: str
    data: Dict[str, Any]
    delay_after: float = 0.0
    timestamp: float = 0.0
    
    def __post_init__(self):
        if self.timestamp == 0.0:
            self.timestamp = time.time()

class CommandQueue:
    """Queue system for batching and executing robot commands."""
    
    def __init__(self, datachannel=None):
        self._queue: List[Command] = []
        self._datachannel = datachannel
        self._executing = False
        self._execution_task: Optional[asyncio.Task] = None
        self._callbacks: List[Callable[[Command, bool], None]] = []
    
    def set_datachannel(self, datachannel) -> None:
        """Set datachannel for command execution."""
        self._datachannel = datachannel
    
    def add_callback(self, callback: Callable[[Command, bool], None]) -> None:
        """Add execution callback (command, success)."""
        self._callbacks.append(callback)
    
    def remove_callback(self, callback: Callable[[Command, bool], None]) -> None:
        """Remove execution callback."""
        if callback in self._callbacks:
            self._callbacks.remove(callback)
    
    def add_command(self, command: Command) -> None:
        """Add command to queue."""
        self._queue.append(command)
        logger.debug(f"Added command to queue: {command.type.value}")
    
    def add_sport_command(self, action: str, params: Optional[Dict[str, Any]] = None, delay_after: float = 0.0) -> None:
        """Add sport command to queue."""
        if action not in SPORT_CMD:
            raise ValueError(f"Unknown sport command: {action}")
        
        data = {"api_id": SPORT_CMD[action]}
        if params:
            data["parameter"] = params
        
        command = Command(
            type=CommandType.SPORT,
            topic=RTC_TOPIC["SPORT_MOD"],
            data=data,
            delay_after=delay_after
        )
        self.add_command(command)
    
    def add_motion_switch(self, mode: str, delay_after: float = 0.0) -> None:
        """Add motion mode switch command."""
        command = Command(
            type=CommandType.MOTION_SWITCH,
            topic=RTC_TOPIC["MOTION_SWITCHER"],
            data={"api_id": 1002, "parameter": {"name": mode}},
            delay_after=delay_after
        )
        self.add_command(command)
    
    def add_delay(self, duration: float) -> None:
        """Add delay command."""
        command = Command(
            type=CommandType.DELAY,
            topic="",
            data={},
            delay_after=duration
        )
        self.add_command(command)
    
    def add_custom_command(self, topic: str, data: Dict[str, Any], delay_after: float = 0.0) -> None:
        """Add custom command to queue."""
        command = Command(
            type=CommandType.CUSTOM,
            topic=topic,
            data=data,
            delay_after=delay_after
        )
        self.add_command(command)
    
    def clear(self) -> None:
        """Clear all commands from queue."""
        self._queue.clear()
        logger.info("Command queue cleared")
    
    def size(self) -> int:
        """Get queue size."""
        return len(self._queue)
    
    def is_empty(self) -> bool:
        """Check if queue is empty."""
        return len(self._queue) == 0
    
    def is_executing(self) -> bool:
        """Check if queue is currently executing."""
        return self._executing
    
    async def execute(self, stop_on_error: bool = False) -> bool:
        """Execute all commands in queue."""
        if self._executing:
            logger.warning("Queue is already executing")
            return False
        
        if not self._datachannel:
            logger.error("No datachannel set for command execution")
            return False
        
        if self.is_empty():
            logger.info("Queue is empty, nothing to execute")
            return True
        
        self._executing = True
        success = True
        
        try:
            logger.info(f"Executing {len(self._queue)} commands")
            
            for i, command in enumerate(self._queue):
                try:
                    logger.debug(f"Executing command {i+1}/{len(self._queue)}: {command.type.value}")
                    
                    if command.type == CommandType.DELAY:
                        await asyncio.sleep(command.delay_after)
                    else:
                        await self._execute_command(command)
                    
                    # Notify callbacks of success
                    for callback in self._callbacks:
                        try:
                            callback(command, True)
                        except Exception as e:
                            logger.error(f"Error in command callback: {e}")
                    
                    # Delay after command if specified
                    if command.delay_after > 0:
                        await asyncio.sleep(command.delay_after)
                
                except Exception as e:
                    logger.error(f"Error executing command {i+1}: {e}")
                    success = False
                    
                    # Notify callbacks of failure
                    for callback in self._callbacks:
                        try:
                            callback(command, False)
                        except Exception as e:
                            logger.error(f"Error in command callback: {e}")
                    
                    if stop_on_error:
                        break
            
            logger.info(f"Queue execution completed. Success: {success}")
            
        finally:
            self._executing = False
        
        return success
    
    async def _execute_command(self, command: Command) -> None:
        """Execute individual command."""
        if command.type == CommandType.DELAY:
            return  # Handled in execute()
        
        try:
            await self._datachannel.pub_sub.publish_request_new(
                command.topic,
                command.data
            )
        except Exception as e:
            raise Exception(f"Failed to execute {command.type.value} command: {e}")
    
    async def execute_async(self, stop_on_error: bool = False) -> asyncio.Task:
        """Execute queue asynchronously and return task."""
        if self._execution_task and not self._execution_task.done():
            logger.warning("Async execution already in progress")
            return self._execution_task
        
        self._execution_task = asyncio.create_task(self.execute(stop_on_error))
        return self._execution_task
    
    async def stop_execution(self) -> None:
        """Stop current execution."""
        if self._execution_task and not self._execution_task.done():
            self._execution_task.cancel()
            try:
                await self._execution_task
            except asyncio.CancelledError:
                pass
        self._executing = False
        logger.info("Queue execution stopped")
    
    def save_to_file(self, filepath: Union[str, Path]) -> None:
        """Save queue to JSON file."""
        try:
            data = {
                "commands": [asdict(cmd) for cmd in self._queue],
                "created_at": time.time(),
                "version": "1.0"
            }
            
            with open(filepath, 'w') as f:
                json.dump(data, f, indent=2)
            
            logger.info(f"Saved {len(self._queue)} commands to {filepath}")
            
        except Exception as e:
            logger.error(f"Failed to save queue to file: {e}")
            raise
    
    def load_from_file(self, filepath: Union[str, Path], append: bool = False) -> None:
        """Load queue from JSON file."""
        try:
            with open(filepath, 'r') as f:
                data = json.load(f)
            
            if not append:
                self.clear()
            
            commands_data = data.get("commands", [])
            for cmd_data in commands_data:
                # Convert string enum back to enum
                cmd_data["type"] = CommandType(cmd_data["type"])
                command = Command(**cmd_data)
                self.add_command(command)
            
            logger.info(f"Loaded {len(commands_data)} commands from {filepath}")
            
        except Exception as e:
            logger.error(f"Failed to load queue from file: {e}")
            raise

class CommandRecorder:
    """Records commands for later playback."""
    
    def __init__(self):
        self._recording = False
        self._recorded_commands: List[Command] = []
        self._start_time = 0.0
    
    def start_recording(self) -> None:
        """Start recording commands."""
        self._recording = True
        self._recorded_commands.clear()
        self._start_time = time.time()
        logger.info("Started command recording")
    
    def stop_recording(self) -> None:
        """Stop recording commands."""
        self._recording = False
        logger.info(f"Stopped recording. Captured {len(self._recorded_commands)} commands")
    
    def is_recording(self) -> bool:
        """Check if currently recording."""
        return self._recording
    
    def record_command(self, command: Command) -> None:
        """Record a command with timing."""
        if not self._recording:
            return
        
        # Adjust timestamp to be relative to recording start
        relative_command = Command(
            type=command.type,
            topic=command.topic,
            data=command.data.copy(),
            delay_after=command.delay_after,
            timestamp=command.timestamp - self._start_time
        )
        
        self._recorded_commands.append(relative_command)
        logger.debug(f"Recorded command: {command.type.value}")
    
    def get_recorded_commands(self) -> List[Command]:
        """Get list of recorded commands."""
        return self._recorded_commands.copy()
    
    def create_queue_from_recording(self) -> CommandQueue:
        """Create command queue from recorded commands."""
        queue = CommandQueue()
        
        # Add commands with proper timing
        last_timestamp = 0.0
        for command in self._recorded_commands:
            # Calculate delay based on timestamp difference
            delay = command.timestamp - last_timestamp
            if delay > 0.1:  # Only add significant delays
                queue.add_delay(delay)
            
            queue.add_command(command)
            last_timestamp = command.timestamp
        
        return queue
    
    def save_recording(self, filepath: Union[str, Path]) -> None:
        """Save recorded commands to file."""
        queue = self.create_queue_from_recording()
        queue.save_to_file(filepath)
    
    def clear_recording(self) -> None:
        """Clear recorded commands."""
        self._recorded_commands.clear()
        logger.info("Cleared recorded commands")