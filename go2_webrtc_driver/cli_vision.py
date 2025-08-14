"""CLI extension for vision tracking commands."""

import asyncio
import argparse
from .cli import Go2CLI
from .vision.object_tracker import VisionTracker
from .vision.follow_behavior import SimpleFollower
from .connection_manager import get_connection_manager, ConnectionInfo
from .constants import WebRTCConnectionMethod
from .logger import get_logger

logger = get_logger(__name__)

class VisionCLI(Go2CLI):
    """Extended CLI with vision tracking commands."""
    
    def create_parser(self) -> argparse.ArgumentParser:
        """Create parser with vision commands."""
        parser = super().create_parser()
        
        # Vision tracking commands
        vision_parser = parser.add_subparsers().add_parser('vision', help='Vision tracking commands')
        vision_subparsers = vision_parser.add_subparsers(dest='vision_action')
        
        # Follow barcode command
        barcode_parser = vision_subparsers.add_parser('follow-barcode', help='Follow a specific barcode')
        barcode_parser.add_argument('barcode', help='Barcode data to follow')
        barcode_parser.add_argument('--duration', type=float, default=60.0, help='Follow duration in seconds')
        
        # Follow object command
        object_parser = vision_subparsers.add_parser('follow-object', help='Follow a specific object')
        object_parser.add_argument('object_class', help='Object class to follow (e.g., person, car)')
        object_parser.add_argument('--duration', type=float, default=60.0, help='Follow duration in seconds')
        
        # Test vision command
        vision_subparsers.add_parser('test', help='Test vision detection without movement')
        
        return parser
    
    async def cmd_vision(self, args) -> None:
        """Handle vision commands."""
        if args.vision_action == 'follow-barcode':
            await self.cmd_follow_barcode(args)
        elif args.vision_action == 'follow-object':
            await self.cmd_follow_object(args)
        elif args.vision_action == 'test':
            await self.cmd_test_vision(args)
    
    async def cmd_follow_barcode(self, args) -> None:
        """Follow barcode command."""
        info = self.create_connection_info(args)
        
        async with self.connection_manager.get_connection(info) as conn:
            follower = SimpleFollower(conn.datachannel)
            
            print(f"Following barcode '{args.barcode}' for {args.duration} seconds")
            await follower.follow_barcode_simple(args.barcode, args.duration)
            print("Barcode following completed")
    
    async def cmd_follow_object(self, args) -> None:
        """Follow object command."""
        info = self.create_connection_info(args)
        
        async with self.connection_manager.get_connection(info) as conn:
            from .vision.follow_behavior import FollowBehavior
            
            behavior = FollowBehavior(conn.datachannel, conn.video)
            
            print(f"Following {args.object_class} for {args.duration} seconds")
            await behavior.follow_object(args.object_class)
            await asyncio.sleep(args.duration)
            await behavior.stop_following()
            print("Object following completed")
    
    async def cmd_test_vision(self, args) -> None:
        """Test vision detection."""
        try:
            import cv2
            
            vision_tracker = VisionTracker()
            cap = cv2.VideoCapture(0)
            
            print("Testing vision detection. Press 'q' to quit.")
            
            while True:
                ret, frame = cap.read()
                if not ret:
                    continue
                
                annotated_frame, _ = vision_tracker.process_frame(frame)
                cv2.imshow("Vision Test", annotated_frame)
                
                if cv2.waitKey(1) & 0xFF == ord('q'):
                    break
            
            cap.release()
            cv2.destroyAllWindows()
            
        except ImportError:
            print("OpenCV not available for vision testing")
        except Exception as e:
            print(f"Vision test error: {e}")
    
    async def run(self, args=None) -> None:
        """Run CLI with vision support."""
        parser = self.create_parser()
        parsed_args = parser.parse_args(args)
        
        if not parsed_args.command:
            parser.print_help()
            return
        
        try:
            if parsed_args.command == 'vision':
                await self.cmd_vision(parsed_args)
            else:
                # Handle regular commands
                await super().run(args)
        
        except Exception as e:
            logger.error(f"Vision CLI error: {e}")
            print(f"Error: {e}")
        
        finally:
            await self.connection_manager.close()

def main():
    """Main vision CLI entry point."""
    cli = VisionCLI()
    asyncio.run(cli.run())

if __name__ == "__main__":
    main()