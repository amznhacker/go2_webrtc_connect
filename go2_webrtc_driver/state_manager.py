"""Robot state management with caching and synchronization."""

import asyncio
import time
from typing import Dict, Any, Optional, Callable, List
from dataclasses import dataclass, field
from enum import Enum
from .constants import RTC_TOPIC
from .logger import get_logger

logger = get_logger(__name__)

class RobotMode(Enum):
    """Robot operation modes."""
    UNKNOWN = "unknown"
    NORMAL = "normal"
    AI = "ai"
    SPORT = "sport"

@dataclass
class RobotState:
    """Complete robot state information."""
    # Basic state
    mode: RobotMode = RobotMode.UNKNOWN
    battery_level: float = 0.0
    temperature: float = 0.0
    
    # Position and orientation
    position: Dict[str, float] = field(default_factory=lambda: {"x": 0.0, "y": 0.0, "z": 0.0})
    orientation: Dict[str, float] = field(default_factory=lambda: {"roll": 0.0, "pitch": 0.0, "yaw": 0.0})
    velocity: Dict[str, float] = field(default_factory=lambda: {"x": 0.0, "y": 0.0, "z": 0.0})
    
    # Motor states
    motor_states: Dict[str, Any] = field(default_factory=dict)
    
    # Sensor data
    imu_data: Dict[str, Any] = field(default_factory=dict)
    lidar_data: Optional[Any] = None
    
    # Connection state
    is_connected: bool = False
    last_update: float = field(default_factory=time.time)
    
    # Error states
    errors: List[str] = field(default_factory=list)

class StateManager:
    """Manages robot state with caching and real-time updates."""
    
    def __init__(self, update_interval: float = 0.1):
        self.state = RobotState()
        self.update_interval = update_interval
        self._subscribers: Dict[str, List[Callable[[RobotState], None]]] = {}
        self._update_task: Optional[asyncio.Task] = None
        self._running = False
        self._datachannel = None
        self._lock = asyncio.Lock()
    
    def set_datachannel(self, datachannel) -> None:
        """Set datachannel for state updates."""
        self._datachannel = datachannel
    
    async def start(self) -> None:
        """Start state monitoring."""
        if self._running:
            return
        
        self._running = True
        self._update_task = asyncio.create_task(self._update_loop())
        logger.info("State manager started")
    
    async def stop(self) -> None:
        """Stop state monitoring."""
        self._running = False
        if self._update_task:
            self._update_task.cancel()
            try:
                await self._update_task
            except asyncio.CancelledError:
                pass
        logger.info("State manager stopped")
    
    def subscribe(self, event_type: str, callback: Callable[[RobotState], None]) -> None:
        """Subscribe to state change events."""
        if event_type not in self._subscribers:
            self._subscribers[event_type] = []
        self._subscribers[event_type].append(callback)
    
    def unsubscribe(self, event_type: str, callback: Callable[[RobotState], None]) -> None:
        """Unsubscribe from state change events."""
        if event_type in self._subscribers and callback in self._subscribers[event_type]:
            self._subscribers[event_type].remove(callback)
    
    def _notify_subscribers(self, event_type: str) -> None:
        """Notify subscribers of state changes."""
        if event_type in self._subscribers:
            for callback in self._subscribers[event_type]:
                try:
                    callback(self.state)
                except Exception as e:
                    logger.error(f"Error in state subscriber callback: {e}")
    
    async def _update_loop(self) -> None:
        """Main state update loop."""
        while self._running:
            try:
                await self._update_state()
                await asyncio.sleep(self.update_interval)
            except Exception as e:
                logger.error(f"Error in state update loop: {e}")
                await asyncio.sleep(1.0)  # Longer delay on error
    
    async def _update_state(self) -> None:
        """Update robot state from datachannel."""
        if not self._datachannel:
            return
        
        async with self._lock:
            try:
                # Get low-level state
                low_state = await self._get_low_state()
                if low_state:
                    await self._process_low_state(low_state)
                
                # Get motion mode
                motion_mode = await self._get_motion_mode()
                if motion_mode:
                    await self._process_motion_mode(motion_mode)
                
                # Update timestamp
                self.state.last_update = time.time()
                
                # Notify subscribers
                self._notify_subscribers("state_updated")
                
            except Exception as e:
                logger.error(f"Error updating state: {e}")
    
    async def _get_low_state(self) -> Optional[Dict[str, Any]]:
        """Get low-level robot state."""
        try:
            response = await self._datachannel.pub_sub.publish_request_new(
                RTC_TOPIC["LOW_STATE"], {}, timeout=1.0
            )
            return response.get('data') if response else None
        except Exception as e:
            logger.debug(f"Failed to get low state: {e}")
            return None
    
    async def _get_motion_mode(self) -> Optional[Dict[str, Any]]:
        """Get current motion mode."""
        try:
            response = await self._datachannel.pub_sub.publish_request_new(
                RTC_TOPIC["MOTION_SWITCHER"], {"api_id": 1001}, timeout=1.0
            )
            return response.get('data') if response else None
        except Exception as e:
            logger.debug(f"Failed to get motion mode: {e}")
            return None
    
    async def _process_low_state(self, data: Dict[str, Any]) -> None:
        """Process low-level state data."""
        try:
            # Extract battery info
            if 'battery' in data:
                self.state.battery_level = data['battery'].get('level', 0.0)
            
            # Extract IMU data
            if 'imu' in data:
                self.state.imu_data = data['imu']
                
                # Update orientation from IMU
                if 'orientation' in data['imu']:
                    orient = data['imu']['orientation']
                    self.state.orientation.update({
                        'roll': orient.get('roll', 0.0),
                        'pitch': orient.get('pitch', 0.0),
                        'yaw': orient.get('yaw', 0.0)
                    })
            
            # Extract motor states
            if 'motors' in data:
                self.state.motor_states = data['motors']
            
            # Extract position if available
            if 'position' in data:
                pos = data['position']
                self.state.position.update({
                    'x': pos.get('x', 0.0),
                    'y': pos.get('y', 0.0),
                    'z': pos.get('z', 0.0)
                })
            
            # Extract velocity if available
            if 'velocity' in data:
                vel = data['velocity']
                self.state.velocity.update({
                    'x': vel.get('x', 0.0),
                    'y': vel.get('y', 0.0),
                    'z': vel.get('z', 0.0)
                })
                
        except Exception as e:
            logger.error(f"Error processing low state: {e}")
    
    async def _process_motion_mode(self, data: Dict[str, Any]) -> None:
        """Process motion mode data."""
        try:
            if 'data' in data and 'name' in data['data']:
                mode_name = data['data']['name']
                try:
                    self.state.mode = RobotMode(mode_name)
                except ValueError:
                    self.state.mode = RobotMode.UNKNOWN
                    logger.warning(f"Unknown robot mode: {mode_name}")
        except Exception as e:
            logger.error(f"Error processing motion mode: {e}")
    
    def get_state(self) -> RobotState:
        """Get current robot state."""
        return self.state
    
    def is_state_fresh(self, max_age: float = 5.0) -> bool:
        """Check if state data is fresh."""
        return (time.time() - self.state.last_update) < max_age
    
    async def wait_for_mode(self, target_mode: RobotMode, timeout: float = 10.0) -> bool:
        """Wait for robot to reach target mode."""
        start_time = time.time()
        
        while time.time() - start_time < timeout:
            if self.state.mode == target_mode:
                return True
            await asyncio.sleep(0.1)
        
        return False
    
    async def wait_for_connection(self, timeout: float = 30.0) -> bool:
        """Wait for robot connection."""
        start_time = time.time()
        
        while time.time() - start_time < timeout:
            if self.state.is_connected:
                return True
            await asyncio.sleep(0.1)
        
        return False