"""Example: Robot follows a person using YOLO object detection."""

import asyncio
import cv2
import numpy as np
from go2_webrtc_driver import Go2WebRTCConnection, WebRTCConnectionMethod
from go2_webrtc_driver.vision.object_tracker import VisionTracker
from go2_webrtc_driver.constants import RTC_TOPIC, SPORT_CMD
from go2_webrtc_driver.logger import get_logger

logger = get_logger(__name__)

async def follow_person_demo():
    """Demo for person following using YOLO."""
    
    # Connect to robot
    conn = Go2WebRTCConnection(WebRTCConnectionMethod.LocalSTA, ip="192.168.8.181")
    await conn.connect()
    
    # Initialize vision tracker
    vision_tracker = VisionTracker(use_yolo=True, use_barcode=False)
    vision_tracker.set_object_target("person")
    
    # Set robot to normal mode
    await conn.datachannel.pub_sub.publish_request_new(
        RTC_TOPIC["MOTION_SWITCHER"],
        {"api_id": 1002, "parameter": {"name": "normal"}}
    )
    await asyncio.sleep(3)
    
    print("Person following started. Press 'q' to quit.")
    
    try:
        # Use webcam for demo (replace with robot's video stream)
        cap = cv2.VideoCapture(0)
        
        while True:
            ret, frame = cap.read()
            if not ret:
                continue
            
            # Process frame for person detection
            annotated_frame, movement_cmd = vision_tracker.process_frame(frame)
            
            # Display frame
            cv2.imshow("Person Following", annotated_frame)
            
            # Execute movement command
            if movement_cmd:
                logger.info(f"Following person: x={movement_cmd['x']:.2f}, z={movement_cmd['z']:.2f}")
                await conn.datachannel.pub_sub.publish_request_new(
                    RTC_TOPIC["SPORT_MOD"],
                    {
                        "api_id": SPORT_CMD["Move"],
                        "parameter": movement_cmd
                    }
                )
            else:
                # Stop if no person detected
                await conn.datachannel.pub_sub.publish_request_new(
                    RTC_TOPIC["SPORT_MOD"],
                    {"api_id": SPORT_CMD["StopMove"]}
                )
            
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break
            
            await asyncio.sleep(0.1)
    
    finally:
        cap.release()
        cv2.destroyAllWindows()
        
        # Stop robot
        await conn.datachannel.pub_sub.publish_request_new(
            RTC_TOPIC["SPORT_MOD"],
            {"api_id": SPORT_CMD["StopMove"]}
        )
        
        await conn.disconnect()

if __name__ == "__main__":
    asyncio.run(follow_person_demo())