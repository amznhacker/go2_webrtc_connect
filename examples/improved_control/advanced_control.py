"""Advanced robot control example using improved driver features."""

import asyncio
import logging
from go2_webrtc_driver.connection_manager import get_connection_manager, ConnectionInfo
from go2_webrtc_driver.constants import WebRTCConnectionMethod
from go2_webrtc_driver.command_queue import CommandQueue, CommandRecorder
from go2_webrtc_driver.state_manager import StateManager, RobotMode
from go2_webrtc_driver.config import get_config_manager
from go2_webrtc_driver.logger import get_logger

# Configure logging
logger = get_logger(__name__)

async def main():
    """Advanced control example with state management and command queuing."""
    
    # Configure logging level
    config_manager = get_config_manager()
    config_manager.config.logging.level = "INFO"
    
    # Create connection info
    connection_info = ConnectionInfo(
        method=WebRTCConnectionMethod.LocalSTA,
        ip="192.168.8.181"  # Replace with your robot's IP
    )
    
    # Get connection manager
    conn_manager = get_connection_manager()
    
    try:
        # Use connection manager with automatic cleanup
        async with conn_manager.get_connection(connection_info) as conn:
            logger.info("Connected to Go2 robot")
            
            # Initialize state manager
            state_manager = StateManager(update_interval=0.2)
            state_manager.set_datachannel(conn.datachannel)
            
            # Subscribe to state changes
            def on_state_update(state):
                logger.info(f"Robot mode: {state.mode.value}, Battery: {state.battery_level:.1f}%")
            
            state_manager.subscribe("state_updated", on_state_update)
            
            # Start state monitoring
            await state_manager.start()
            
            # Wait for initial state
            await asyncio.sleep(2)
            
            # Create command queue for choreographed movements
            queue = CommandQueue(conn.datachannel)
            
            # Add callback to monitor command execution
            def on_command_executed(command, success):
                status = "✓" if success else "✗"
                logger.info(f"{status} Executed: {command.type.value}")
            
            queue.add_callback(on_command_executed)
            
            # Build a sequence of movements
            logger.info("Building movement sequence...")
            
            # Ensure we're in normal mode
            queue.add_motion_switch("normal", delay_after=3.0)
            
            # Greeting sequence
            queue.add_sport_command("Hello", delay_after=2.0)
            queue.add_sport_command("Stretch", delay_after=3.0)
            
            # Movement sequence
            queue.add_sport_command("Move", {"x": 0.3, "y": 0, "z": 0}, delay_after=2.0)
            queue.add_sport_command("StopMove", delay_after=1.0)
            
            # Turn sequence
            queue.add_sport_command("Move", {"x": 0, "y": 0, "z": 0.5}, delay_after=2.0)
            queue.add_sport_command("StopMove", delay_after=1.0)
            
            # Dance moves
            queue.add_sport_command("WiggleHips", delay_after=3.0)
            queue.add_sport_command("Dance1", delay_after=5.0)
            
            # Final greeting
            queue.add_sport_command("Hello", delay_after=2.0)
            queue.add_sport_command("Sit", delay_after=2.0)
            
            logger.info(f"Queue built with {queue.size()} commands")
            
            # Save the sequence for later use
            queue.save_to_file("choreography_sequence.json")
            logger.info("Saved choreography sequence to file")
            
            # Wait for robot to be ready
            logger.info("Waiting for robot to be in normal mode...")
            await state_manager.wait_for_mode(RobotMode.NORMAL, timeout=15.0)
            
            # Execute the choreographed sequence
            logger.info("Executing choreographed sequence...")
            success = await queue.execute(stop_on_error=False)
            
            if success:
                logger.info("✓ Choreography completed successfully!")
            else:
                logger.warning("⚠ Some commands in choreography failed")
            
            # Demonstrate command recording
            logger.info("Starting command recording for 10 seconds...")
            recorder = CommandRecorder()
            recorder.start_recording()
            
            # Manual commands during recording
            await conn.datachannel.pub_sub.publish_request_new(
                "rt/api/sport/request",
                {"api_id": 1016}  # Hello command
            )
            await asyncio.sleep(2)
            
            await conn.datachannel.pub_sub.publish_request_new(
                "rt/api/sport/request", 
                {"api_id": 1017}  # Stretch command
            )
            await asyncio.sleep(3)
            
            recorder.stop_recording()
            
            # Save recorded sequence
            recorder.save_recording("recorded_sequence.json")
            logger.info("Saved recorded sequence to file")
            
            # Create queue from recording and execute
            recorded_queue = recorder.create_queue_from_recording()
            logger.info(f"Created queue from recording with {recorded_queue.size()} commands")
            
            # Stop state manager
            await state_manager.stop()
            
            logger.info("Advanced control demo completed!")
            
    except Exception as e:
        logger.error(f"Error in advanced control demo: {e}")
        raise
    
    finally:
        # Cleanup
        await conn_manager.close()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nDemo interrupted by user")
    except Exception as e:
        print(f"Demo failed: {e}")