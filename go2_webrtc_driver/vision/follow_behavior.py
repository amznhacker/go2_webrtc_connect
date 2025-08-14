"""Autonomous following behavior using vision tracking."""

import asyncio
import cv2
import numpy as np
from typing import Optional, Callable
from ..logger import get_logger
from ..constants import RTC_TOPIC, SPORT_CMD
from .object_tracker import VisionTracker

logger = get_logger(__name__)

class FollowBehavior:
    """Autonomous following behavior controller."""
    
    def __init__(self, datachannel, video_channel):
        self.datachannel = datachannel
        self.video_channel = video_channel
        self.vision_tracker = VisionTracker()
        
        # Control state
        self.following = False
        self.follow_task: Optional[asyncio.Task] = None
        self.frame_callback: Optional[Callable] = None
        
        # Safety parameters
        self.max_follow_time = 300  # 5 minutes max
        self.safety_timeout = 5.0   # Stop if no detection for 5 seconds
        self.last_detection_time = 0
    
    def set_frame_callback(self, callback: Callable[[np.ndarray], None]) -> None:
        """Set callback for processed frames (for display)."""
        self.frame_callback = callback
    
    async def follow_object(self, class_name: str) -> None:
        """Start following a specific object class."""
        if self.following:
            await self.stop_following()
        
        self.vision_tracker.set_object_target(class_name)
        await self._start_following()
    
    async def follow_barcode(self, barcode_data: str) -> None:
        """Start following a specific barcode."""
        if self.following:
            await self.stop_following()
        
        self.vision_tracker.set_barcode_target(barcode_data)
        await self._start_following()
    
    async def _start_following(self) -> None:
        """Start the following behavior."""
        self.following = True
        self.last_detection_time = asyncio.get_event_loop().time()
        
        # Ensure robot is in normal mode
        await self.datachannel.pub_sub.publish_request_new(
            RTC_TOPIC["MOTION_SWITCHER"],
            {"api_id": 1002, "parameter": {"name": "normal"}}
        )
        await asyncio.sleep(2)
        
        # Start following task
        self.follow_task = asyncio.create_task(self._follow_loop())
        logger.info("Started following behavior")
    
    async def stop_following(self) -> None:
        """Stop following behavior."""
        self.following = False
        
        if self.follow_task:
            self.follow_task.cancel()
            try:
                await self.follow_task
            except asyncio.CancelledError:
                pass
        
        # Stop robot movement
        await self.datachannel.pub_sub.publish_request_new(
            RTC_TOPIC["SPORT_MOD"],
            {"api_id": SPORT_CMD["StopMove"]}
        )
        
        self.vision_tracker.stop_tracking()
        logger.info("Stopped following behavior")
    
    async def _follow_loop(self) -> None:
        """Main following control loop."""
        start_time = asyncio.get_event_loop().time()
        
        try:
            while self.following:
                current_time = asyncio.get_event_loop().time()
                
                # Safety timeout checks
                if current_time - start_time > self.max_follow_time:
                    logger.warning("Maximum follow time reached, stopping")
                    break
                
                if current_time - self.last_detection_time > self.safety_timeout:
                    logger.warning("No detection for safety timeout, stopping")
                    break
                
                # Get latest frame from video channel
                frame = await self._get_latest_frame()
                if frame is None:
                    await asyncio.sleep(0.1)
                    continue
                
                # Process frame for tracking
                annotated_frame, movement_cmd = self.vision_tracker.process_frame(frame)
                
                # Send processed frame to callback if set
                if self.frame_callback:
                    try:
                        self.frame_callback(annotated_frame)
                    except Exception as e:
                        logger.error(f"Error in frame callback: {e}")
                
                # Execute movement command if detected
                if movement_cmd:
                    self.last_detection_time = current_time
                    await self._execute_movement(movement_cmd)
                else:
                    # No detection, stop movement
                    await self.datachannel.pub_sub.publish_request_new(
                        RTC_TOPIC["SPORT_MOD"],
                        {"api_id": SPORT_CMD["StopMove"]}
                    )
                
                await asyncio.sleep(0.1)  # 10 FPS control loop
        
        except Exception as e:
            logger.error(f"Error in follow loop: {e}")
        
        finally:
            await self.stop_following()
    
    async def _get_latest_frame(self) -> Optional[np.ndarray]:
        """Get latest frame from video channel."""
        try:
            # This would need to be implemented based on your video channel structure
            # For now, return None - you'll need to integrate with your video system
            return None
        except Exception as e:
            logger.error(f"Error getting frame: {e}")
            return None
    
    async def _execute_movement(self, movement_cmd: dict) -> None:
        """Execute movement command."""
        try:
            # Only send movement if there's significant change
            if abs(movement_cmd["x"]) > 0.05 or abs(movement_cmd["z"]) > 0.05:
                await self.datachannel.pub_sub.publish_request_new(
                    RTC_TOPIC["SPORT_MOD"],
                    {
                        "api_id": SPORT_CMD["Move"],
                        "parameter": {
                            "x": movement_cmd["x"],
                            "y": movement_cmd["y"], 
                            "z": movement_cmd["z"]
                        }
                    }
                )
        except Exception as e:
            logger.error(f"Error executing movement: {e}")

class SimpleFollower:
    """Simplified follower for quick setup."""
    
    def __init__(self, datachannel):
        self.datachannel = datachannel
        self.vision_tracker = VisionTracker(use_yolo=False, use_barcode=True)  # Barcode only for simplicity
    
    async def follow_barcode_simple(self, barcode_data: str, duration: float = 60.0) -> None:
        """Simple barcode following for specified duration."""
        self.vision_tracker.set_barcode_target(barcode_data)
        
        # Set to normal mode
        await self.datachannel.pub_sub.publish_request_new(
            RTC_TOPIC["MOTION_SWITCHER"],
            {"api_id": 1002, "parameter": {"name": "normal"}}
        )
        await asyncio.sleep(2)
        
        start_time = asyncio.get_event_loop().time()
        logger.info(f"Following barcode '{barcode_data}' for {duration} seconds")
        
        try:
            while asyncio.get_event_loop().time() - start_time < duration:
                # In a real implementation, you'd get frames from video stream
                # For now, this is a placeholder structure
                
                # Simulate frame processing
                await asyncio.sleep(0.2)  # 5 FPS
                
                # You would process actual video frames here:
                # frame = get_video_frame()
                # annotated_frame, movement_cmd = self.vision_tracker.process_frame(frame)
                # if movement_cmd:
                #     await self._execute_movement(movement_cmd)
        
        finally:
            # Stop movement
            await self.datachannel.pub_sub.publish_request_new(
                RTC_TOPIC["SPORT_MOD"],
                {"api_id": SPORT_CMD["StopMove"]}
            )
            logger.info("Finished following")