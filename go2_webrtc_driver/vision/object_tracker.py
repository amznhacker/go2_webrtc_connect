"""Object tracking using YOLO and barcode detection."""

import cv2
import numpy as np
from typing import Optional, Tuple, List, Dict, Any
from dataclasses import dataclass
from ..logger import get_logger

logger = get_logger(__name__)

@dataclass
class Detection:
    """Object detection result."""
    class_id: int
    class_name: str
    confidence: float
    bbox: Tuple[int, int, int, int]  # x, y, w, h
    center: Tuple[int, int]

@dataclass
class BarcodeDetection:
    """Barcode detection result."""
    data: str
    bbox: Tuple[int, int, int, int]
    center: Tuple[int, int]

class YOLOTracker:
    """YOLO-based object tracker."""
    
    def __init__(self, model_path: Optional[str] = None, confidence_threshold: float = 0.5):
        self.confidence_threshold = confidence_threshold
        self.net = None
        self.output_layers = None
        self.classes = []
        
        if model_path:
            self.load_model(model_path)
        else:
            # Use OpenCV's DNN module with pre-trained YOLO
            try:
                self.net = cv2.dnn.readNet("yolov4.weights", "yolov4.cfg")
                with open("coco.names", "r") as f:
                    self.classes = [line.strip() for line in f.readlines()]
                self.output_layers = self.net.getUnconnectedOutLayersNames()
                logger.info("YOLO model loaded successfully")
            except Exception as e:
                logger.warning(f"Could not load YOLO model: {e}")
    
    def load_model(self, model_path: str) -> None:
        """Load YOLO model from path."""
        try:
            # Assuming ONNX format for simplicity
            self.net = cv2.dnn.readNetFromONNX(model_path)
            self.output_layers = self.net.getUnconnectedOutLayersNames()
            logger.info(f"Loaded YOLO model from {model_path}")
        except Exception as e:
            logger.error(f"Failed to load model: {e}")
    
    def detect_objects(self, frame: np.ndarray, target_classes: Optional[List[str]] = None) -> List[Detection]:
        """Detect objects in frame."""
        if self.net is None:
            return []
        
        height, width = frame.shape[:2]
        
        # Prepare input
        blob = cv2.dnn.blobFromImage(frame, 1/255.0, (416, 416), swapRB=True, crop=False)
        self.net.setInput(blob)
        
        # Run inference
        outputs = self.net.forward(self.output_layers)
        
        # Process detections
        detections = []
        for output in outputs:
            for detection in output:
                scores = detection[5:]
                class_id = np.argmax(scores)
                confidence = scores[class_id]
                
                if confidence > self.confidence_threshold:
                    # Get bounding box
                    center_x = int(detection[0] * width)
                    center_y = int(detection[1] * height)
                    w = int(detection[2] * width)
                    h = int(detection[3] * height)
                    x = int(center_x - w/2)
                    y = int(center_y - h/2)
                    
                    class_name = self.classes[class_id] if class_id < len(self.classes) else f"class_{class_id}"
                    
                    # Filter by target classes if specified
                    if target_classes and class_name not in target_classes:
                        continue
                    
                    detections.append(Detection(
                        class_id=class_id,
                        class_name=class_name,
                        confidence=confidence,
                        bbox=(x, y, w, h),
                        center=(center_x, center_y)
                    ))
        
        return detections

class BarcodeTracker:
    """Barcode detection and tracking."""
    
    def __init__(self):
        try:
            import pyzbar.pyzbar as pyzbar
            self.pyzbar = pyzbar
            self.available = True
            logger.info("Barcode detection available")
        except ImportError:
            self.pyzbar = None
            self.available = False
            logger.warning("pyzbar not available - barcode detection disabled")
    
    def detect_barcodes(self, frame: np.ndarray, target_data: Optional[str] = None) -> List[BarcodeDetection]:
        """Detect barcodes in frame."""
        if not self.available:
            return []
        
        # Convert to grayscale for better detection
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        
        # Detect barcodes
        barcodes = self.pyzbar.decode(gray)
        
        detections = []
        for barcode in barcodes:
            # Extract barcode data
            data = barcode.data.decode('utf-8')
            
            # Filter by target data if specified
            if target_data and data != target_data:
                continue
            
            # Get bounding box
            rect = barcode.rect
            x, y, w, h = rect.left, rect.top, rect.width, rect.height
            center_x = x + w // 2
            center_y = y + h // 2
            
            detections.append(BarcodeDetection(
                data=data,
                bbox=(x, y, w, h),
                center=(center_x, center_y)
            ))
        
        return detections

class FollowController:
    """Controls robot movement to follow detected objects."""
    
    def __init__(self, frame_width: int = 640, frame_height: int = 480):
        self.frame_width = frame_width
        self.frame_height = frame_height
        self.center_x = frame_width // 2
        self.center_y = frame_height // 2
        
        # Control parameters
        self.x_deadzone = 50
        self.y_deadzone = 30
        self.max_linear_speed = 0.5
        self.max_angular_speed = 0.8
        self.min_distance_threshold = 100  # pixels
        self.max_distance_threshold = 400  # pixels
    
    def calculate_movement(self, detection_center: Tuple[int, int], bbox: Tuple[int, int, int, int]) -> Dict[str, float]:
        """Calculate movement commands based on detection."""
        target_x, target_y = detection_center
        x, y, w, h = bbox
        
        # Calculate errors
        x_error = target_x - self.center_x
        y_error = target_y - self.center_y
        
        # Calculate object size (distance proxy)
        object_size = w * h
        
        # Initialize movement
        movement = {"x": 0.0, "y": 0.0, "z": 0.0}
        
        # Horizontal tracking (rotation)
        if abs(x_error) > self.x_deadzone:
            # Normalize and scale angular velocity
            angular_vel = -x_error / (self.frame_width / 2) * self.max_angular_speed
            movement["z"] = max(-self.max_angular_speed, min(self.max_angular_speed, angular_vel))
        
        # Distance control (forward/backward)
        if object_size < self.min_distance_threshold:
            # Object too far, move forward
            movement["x"] = self.max_linear_speed * 0.3
        elif object_size > self.max_distance_threshold:
            # Object too close, move backward
            movement["x"] = -self.max_linear_speed * 0.3
        
        return movement
    
    def is_centered(self, detection_center: Tuple[int, int]) -> bool:
        """Check if object is centered in frame."""
        target_x, target_y = detection_center
        x_error = abs(target_x - self.center_x)
        y_error = abs(target_y - self.center_y)
        
        return x_error <= self.x_deadzone and y_error <= self.y_deadzone

class VisionTracker:
    """Combined vision tracking system."""
    
    def __init__(self, use_yolo: bool = True, use_barcode: bool = True):
        self.yolo_tracker = YOLOTracker() if use_yolo else None
        self.barcode_tracker = BarcodeTracker() if use_barcode else None
        self.follow_controller = FollowController()
        
        # Tracking state
        self.tracking_mode = "none"  # "object", "barcode", "none"
        self.target_class = None
        self.target_barcode = None
        self.last_detection = None
    
    def set_object_target(self, class_name: str) -> None:
        """Set target object class to follow."""
        self.tracking_mode = "object"
        self.target_class = class_name
        logger.info(f"Tracking object: {class_name}")
    
    def set_barcode_target(self, barcode_data: str) -> None:
        """Set target barcode to follow."""
        self.tracking_mode = "barcode"
        self.target_barcode = barcode_data
        logger.info(f"Tracking barcode: {barcode_data}")
    
    def stop_tracking(self) -> None:
        """Stop all tracking."""
        self.tracking_mode = "none"
        self.target_class = None
        self.target_barcode = None
        logger.info("Stopped tracking")
    
    def process_frame(self, frame: np.ndarray) -> Tuple[np.ndarray, Optional[Dict[str, float]]]:
        """Process frame and return annotated frame with movement commands."""
        annotated_frame = frame.copy()
        movement_cmd = None
        
        if self.tracking_mode == "object" and self.yolo_tracker:
            detections = self.yolo_tracker.detect_objects(frame, [self.target_class] if self.target_class else None)
            
            if detections:
                # Use the detection with highest confidence
                best_detection = max(detections, key=lambda d: d.confidence)
                movement_cmd = self.follow_controller.calculate_movement(best_detection.center, best_detection.bbox)
                self.last_detection = best_detection
                
                # Draw bounding box
                x, y, w, h = best_detection.bbox
                cv2.rectangle(annotated_frame, (x, y), (x + w, y + h), (0, 255, 0), 2)
                cv2.putText(annotated_frame, f"{best_detection.class_name}: {best_detection.confidence:.2f}", 
                           (x, y - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)
        
        elif self.tracking_mode == "barcode" and self.barcode_tracker:
            detections = self.barcode_tracker.detect_barcodes(frame, self.target_barcode)
            
            if detections:
                # Use the first matching barcode
                barcode_detection = detections[0]
                movement_cmd = self.follow_controller.calculate_movement(barcode_detection.center, barcode_detection.bbox)
                
                # Draw bounding box
                x, y, w, h = barcode_detection.bbox
                cv2.rectangle(annotated_frame, (x, y), (x + w, y + h), (255, 0, 0), 2)
                cv2.putText(annotated_frame, f"Barcode: {barcode_detection.data}", 
                           (x, y - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 0, 0), 2)
        
        # Draw center crosshair
        cv2.line(annotated_frame, (self.follow_controller.center_x - 20, self.follow_controller.center_y), 
                (self.follow_controller.center_x + 20, self.follow_controller.center_y), (0, 0, 255), 2)
        cv2.line(annotated_frame, (self.follow_controller.center_x, self.follow_controller.center_y - 20), 
                (self.follow_controller.center_x, self.follow_controller.center_y + 20), (0, 0, 255), 2)
        
        return annotated_frame, movement_cmd