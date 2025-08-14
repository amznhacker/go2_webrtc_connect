# Vision Tracking for Go2 Robot

This module adds computer vision capabilities to the Go2 WebRTC driver, enabling the robot to follow objects and barcodes using its video stream.

## 🎯 Features

### Object Tracking
- **YOLO Integration**: Real-time object detection using YOLO models
- **Person Following**: Track and follow people automatically
- **Multi-class Support**: Follow any YOLO-detectable object (cars, animals, etc.)
- **Confidence Filtering**: Adjustable detection confidence thresholds

### Barcode Tracking
- **QR Code & Barcode Detection**: Using pyzbar library
- **Specific Target Following**: Follow only specific barcode values
- **Real-time Processing**: Fast barcode detection and tracking

### Movement Control
- **Proportional Control**: Smooth movement based on object position
- **Safety Features**: Automatic stopping, timeout protection
- **Distance Management**: Maintain optimal following distance
- **Deadzone Control**: Prevent jittery movements

## 📦 Installation

```bash
# Install with vision dependencies
pip install -e .[dev]

# Or install vision dependencies manually
pip install opencv-python pyzbar numpy

# For YOLO support, download model files:
# wget https://github.com/AlexeyAB/darknet/releases/download/darknet_yolo_v3_optimal/yolov4.weights
# wget https://github.com/AlexeyAB/darknet/releases/download/darknet_yolo_v3_optimal/yolov4.cfg
# wget https://github.com/AlexeyAB/darknet/releases/download/darknet_yolo_v3_optimal/coco.names
```

## 🚀 Quick Start

### CLI Usage

```bash
# Follow a specific barcode for 60 seconds
go2-vision --ip 192.168.8.181 vision follow-barcode "123456789" --duration 60

# Follow a person for 30 seconds
go2-vision --ip 192.168.8.181 vision follow-object person --duration 30

# Test vision detection without robot movement
go2-vision vision test
```

### Python API

#### Barcode Following
```python
import asyncio
from go2_webrtc_driver import Go2WebRTCConnection, WebRTCConnectionMethod
from go2_webrtc_driver.vision.follow_behavior import SimpleFollower

async def follow_barcode():
    conn = Go2WebRTCConnection(WebRTCConnectionMethod.LocalSTA, ip="192.168.8.181")
    await conn.connect()
    
    follower = SimpleFollower(conn.datachannel)
    await follower.follow_barcode_simple("123456789", duration=60.0)
    
    await conn.disconnect()

asyncio.run(follow_barcode())
```

#### Object Following
```python
import asyncio
from go2_webrtc_driver import Go2WebRTCConnection, WebRTCConnectionMethod
from go2_webrtc_driver.vision.follow_behavior import FollowBehavior

async def follow_person():
    conn = Go2WebRTCConnection(WebRTCConnectionMethod.LocalSTA, ip="192.168.8.181")
    await conn.connect()
    
    behavior = FollowBehavior(conn.datachannel, conn.video)
    await behavior.follow_object("person")
    
    # Follow for 60 seconds
    await asyncio.sleep(60)
    await behavior.stop_following()
    
    await conn.disconnect()

asyncio.run(follow_person())
```

#### Manual Vision Processing
```python
import cv2
from go2_webrtc_driver.vision.object_tracker import VisionTracker

# Initialize tracker
tracker = VisionTracker(use_yolo=True, use_barcode=True)
tracker.set_object_target("person")

# Process video frames
cap = cv2.VideoCapture(0)
while True:
    ret, frame = cap.read()
    if not ret:
        break
    
    # Get annotated frame and movement commands
    annotated_frame, movement_cmd = tracker.process_frame(frame)
    
    # Display result
    cv2.imshow("Tracking", annotated_frame)
    
    # Use movement_cmd to control robot
    if movement_cmd:
        print(f"Move: x={movement_cmd['x']:.2f}, z={movement_cmd['z']:.2f}")
    
    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

cap.release()
cv2.destroyAllWindows()
```

## ⚙️ Configuration

### Control Parameters
```python
from go2_webrtc_driver.vision.object_tracker import FollowController

controller = FollowController()
controller.x_deadzone = 50          # Horizontal deadzone (pixels)
controller.y_deadzone = 30          # Vertical deadzone (pixels)
controller.max_linear_speed = 0.5   # Maximum forward/backward speed
controller.max_angular_speed = 0.8  # Maximum rotation speed
```

### Detection Thresholds
```python
from go2_webrtc_driver.vision.object_tracker import YOLOTracker

tracker = YOLOTracker(confidence_threshold=0.5)  # 50% confidence minimum
```

## 🎮 Supported Objects

### YOLO Classes (COCO Dataset)
- person
- bicycle, car, motorcycle, bus, truck
- cat, dog, horse, sheep, cow
- bottle, cup, fork, knife, spoon
- laptop, mouse, keyboard, cell phone
- And 70+ more classes

### Barcode Types
- QR codes
- Code 128
- Code 39
- EAN-13/UPC-A
- DataMatrix
- PDF417

## 🛡️ Safety Features

### Automatic Safety Stops
- **Timeout Protection**: Stops after maximum follow time (5 minutes default)
- **Detection Loss**: Stops if target lost for 5 seconds
- **Emergency Stop**: Manual stop via CLI or API

### Movement Limits
- **Speed Limiting**: Configurable maximum speeds
- **Deadzone Control**: Prevents micro-movements
- **Distance Management**: Maintains safe following distance

## 📊 Performance Tips

### Optimization
- **Frame Rate**: 10 FPS control loop for smooth movement
- **Detection Frequency**: Balance between accuracy and performance
- **Model Selection**: Use lighter YOLO models for better performance

### Hardware Requirements
- **CPU**: Multi-core recommended for real-time processing
- **Memory**: 2GB+ RAM for YOLO models
- **Camera**: Good lighting conditions improve detection

## 🔧 Troubleshooting

### Common Issues

**No YOLO Detection**
```bash
# Download YOLO model files
wget https://pjreddie.com/media/files/yolov3.weights
wget https://github.com/pjreddie/darknet/blob/master/cfg/yolov3.cfg
wget https://github.com/pjreddie/darknet/blob/master/data/coco.names
```

**Barcode Not Detected**
- Ensure good lighting
- Hold barcode steady and clear
- Try different distances from camera

**Robot Not Moving**
- Check robot is in "normal" mode
- Verify network connection
- Check detection confidence levels

### Debug Mode
```python
# Enable debug logging
from go2_webrtc_driver.config import get_config_manager

config = get_config_manager()
config.config.logging.level = "DEBUG"
config.save()
```

## 🔮 Future Enhancements

- **Multi-target Tracking**: Follow multiple objects simultaneously
- **Path Planning**: Intelligent navigation around obstacles
- **Gesture Recognition**: Follow hand gestures and poses
- **Face Recognition**: Follow specific people by face
- **3D Tracking**: Use depth information for better distance control
- **Learning Behaviors**: Adaptive following patterns

## 📝 Examples

Check the `examples/vision_tracking/` directory for complete working examples:

- `follow_barcode.py` - Comprehensive barcode following demo
- `follow_person.py` - Person following with YOLO
- Advanced integration examples with state management and command queuing

The vision tracking system integrates seamlessly with the existing Go2 WebRTC driver architecture, providing a powerful foundation for autonomous robot behaviors.