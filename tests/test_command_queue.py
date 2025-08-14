"""Tests for command queue system."""

import pytest
import asyncio
import tempfile
from pathlib import Path
from go2_webrtc_driver.command_queue import CommandQueue, Command, CommandType, CommandRecorder

class MockDataChannel:
    """Mock datachannel for testing."""
    
    def __init__(self):
        self.pub_sub = MockPubSub()

class MockPubSub:
    """Mock pub/sub for testing."""
    
    async def publish_request_new(self, topic, data):
        """Mock publish request."""
        return {"status": "success", "topic": topic, "data": data}

class TestCommandQueue:
    """Test command queue functionality."""
    
    def test_add_commands(self):
        """Test adding commands to queue."""
        queue = CommandQueue()
        
        # Add sport command
        queue.add_sport_command("Hello", delay_after=1.0)
        assert queue.size() == 1
        
        # Add motion switch
        queue.add_motion_switch("normal", delay_after=2.0)
        assert queue.size() == 2
        
        # Add delay
        queue.add_delay(3.0)
        assert queue.size() == 3
    
    def test_clear_queue(self):
        """Test clearing queue."""
        queue = CommandQueue()
        queue.add_sport_command("Hello")
        queue.add_delay(1.0)
        
        assert queue.size() == 2
        queue.clear()
        assert queue.size() == 0
        assert queue.is_empty()
    
    @pytest.mark.asyncio
    async def test_execute_queue(self):
        """Test queue execution."""
        queue = CommandQueue()
        mock_datachannel = MockDataChannel()
        queue.set_datachannel(mock_datachannel)
        
        # Add commands
        queue.add_sport_command("Hello")
        queue.add_motion_switch("normal")
        
        # Execute
        success = await queue.execute()
        assert success
    
    def test_save_load_queue(self):
        """Test saving and loading queue."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            filepath = f.name
        
        try:
            # Create and populate queue
            queue1 = CommandQueue()
            queue1.add_sport_command("Hello", delay_after=1.0)
            queue1.add_motion_switch("normal")
            
            # Save to file
            queue1.save_to_file(filepath)
            
            # Load into new queue
            queue2 = CommandQueue()
            queue2.load_from_file(filepath)
            
            # Verify
            assert queue2.size() == queue1.size()
            
        finally:
            Path(filepath).unlink(missing_ok=True)

class TestCommandRecorder:
    """Test command recorder functionality."""
    
    def test_recording_lifecycle(self):
        """Test recording start/stop."""
        recorder = CommandRecorder()
        
        assert not recorder.is_recording()
        
        recorder.start_recording()
        assert recorder.is_recording()
        
        recorder.stop_recording()
        assert not recorder.is_recording()
    
    def test_record_commands(self):
        """Test recording commands."""
        recorder = CommandRecorder()
        recorder.start_recording()
        
        # Record some commands
        cmd1 = Command(CommandType.SPORT, "topic1", {"test": 1})
        cmd2 = Command(CommandType.DELAY, "", {}, delay_after=1.0)
        
        recorder.record_command(cmd1)
        recorder.record_command(cmd2)
        
        recorded = recorder.get_recorded_commands()
        assert len(recorded) == 2
        assert recorded[0].type == CommandType.SPORT
        assert recorded[1].type == CommandType.DELAY
    
    def test_create_queue_from_recording(self):
        """Test creating queue from recording."""
        recorder = CommandRecorder()
        recorder.start_recording()
        
        # Record commands
        cmd = Command(CommandType.SPORT, "topic", {"test": 1})
        recorder.record_command(cmd)
        recorder.stop_recording()
        
        # Create queue
        queue = recorder.create_queue_from_recording()
        assert queue.size() >= 1  # May include delay commands