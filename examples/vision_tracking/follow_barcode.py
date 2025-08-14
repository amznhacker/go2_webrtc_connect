"""Example: Robot follows a specific barcode using vision tracking."""

import asyncio
import cv2
import numpy as np
from go2_webrtc_driver import Go2WebRTCConnection, WebRTCConnectionMethod
from go2_webrtc_driver.vision.object_tracker import VisionTracker
from go2_webrtc_driver.vision.follow_behavior import FollowBehavior
from go2_webrtc_driver.logger import get_logger

logger = get_logger(__name__)

class BarcodeFollowDemo:
    """Demo for barcode following behavior."""
    
    def __init__(self):
        self.conn = None
        self.follow_behavior = None
        self.vision_tracker = VisionTracker(use_yolo=False, use_barcode=True)
    
    async def setup_connection(self, ip: str = "192.168.8.181"):
        """Setup robot connection."""
        self.conn = Go2WebRTCConnection(WebRTCConnectionMethod.LocalSTA, ip=ip)
        await self.conn.connect()
        
        # Setup follow behavior
        self.follow_behavior = FollowBehavior(self.conn.datachannel, self.conn.video)
        
        # Set frame callback for display
        self.follow_behavior.set_frame_callback(self.display_frame)
    
    def display_frame(self, frame: np.ndarray):
        """Display processed frame with tracking info."""
        cv2.imshow("Go2 Vision Tracking", frame)
        cv2.waitKey(1)
    
    async def manual_barcode_tracking(self, target_barcode: str = "123456789"):
        """Manual barcode tracking with video display."""
        logger.info(f"Starting manual barcode tracking for: {target_barcode}")
        
        # Set tracking target
        self.vision_tracker.set_barcode_target(target_barcode)
        
        # Ensure robot is in normal mode
        await self.conn.datachannel.pub_sub.publish_request_new(
            "rt/api/motion_switcher/request",
            {"api_id": 1002, "parameter": {"name": "normal"}}
        )
        await asyncio.sleep(3)
        
        try:
            # Manual control loop
            while True:
                # Get frame from video stream (simplified - you'd integrate with actual video channel)
                # For demo purposes, we'll use webcam
                cap = cv2.VideoCapture(0)
                ret, frame = cap.read()
                cap.release()
                
                if not ret:
                    logger.warning("Could not get frame")
                    await asyncio.sleep(0.1)
                    continue
                
                # Process frame
                annotated_frame, movement_cmd = self.vision_tracker.process_frame(frame)
                
                # Display frame
                cv2.imshow("Barcode Tracking", annotated_frame)
                
                # Execute movement if barcode detected
                if movement_cmd:
                    logger.info(f"Moving: x={movement_cmd['x']:.2f}, z={movement_cmd['z']:.2f}")
                    await self.conn.datachannel.pub_sub.publish_request_new(
                        "rt/api/sport/request",
                        {
                            "api_id": 1008,  # Move command
                            "parameter": movement_cmd
                        }
                    )
                else:
                    # Stop if no detection
                    await self.conn.datachannel.pub_sub.publish_request_new(
                        "rt/api/sport/request",
                        {"api_id": 1003}  # StopMove
                    )
                
                # Check for exit
                if cv2.waitKey(1) & 0xFF == ord('q'):
                    break
                
                await asyncio.sleep(0.1)
        
        finally:
            cv2.destroyAllWindows()
            # Stop robot
            await self.conn.datachannel.pub_sub.publish_request_new(
                "rt/api/sport/request",
                {"api_id": 1003}  # StopMove
            )
    
    async def autonomous_follow(self, target_barcode: str = "123456789", duration: float = 60.0):
        """Autonomous barcode following."""
        logger.info(f"Starting autonomous follow for barcode: {target_barcode}")
        
        try:
            await self.follow_behavior.follow_barcode(target_barcode)
            
            # Let it run for specified duration
            await asyncio.sleep(duration)
            
        finally:
            await self.follow_behavior.stop_following()
    
    async def cleanup(self):
        """Cleanup resources."""
        if self.follow_behavior:
            await self.follow_behavior.stop_following()
        
        if self.conn:
            await self.conn.disconnect()
        
        cv2.destroyAllWindows()

async def main():
    """Main demo function."""
    demo = BarcodeFollowDemo()
    
    try:
        # Setup connection
        await demo.setup_connection("192.168.8.181")  # Replace with your robot IP
        
        print("Barcode Following Demo")
        print("1. Manual tracking with webcam")
        print("2. Autonomous following (requires robot video stream)")
        
        choice = input("Choose mode (1 or 2): ").strip()
        
        if choice == "1":
            target = input("Enter target barcode (default: 123456789): ").strip()
            if not target:
                target = "123456789"
            
            print(f"Starting manual tracking for barcode: {target}")
            print("Show the barcode to your webcam. Press 'q' to quit.")
            
            await demo.manual_barcode_tracking(target)
        
        elif choice == "2":
            target = input("Enter target barcode (default: 123456789): ").strip()
            if not target:
                target = "123456789"
            
            duration = input("Enter follow duration in seconds (default: 60): ").strip()
            duration = float(duration) if duration else 60.0
            
            print(f"Starting autonomous follow for {duration} seconds")
            await demo.autonomous_follow(target, duration)
        
        else:
            print("Invalid choice")
    
    except KeyboardInterrupt:
        print("\nDemo interrupted by user")
    
    except Exception as e:
        logger.error(f"Demo error: {e}")
        print(f"Error: {e}")
    
    finally:
        await demo.cleanup()

if __name__ == "__main__":
    asyncio.run(main())