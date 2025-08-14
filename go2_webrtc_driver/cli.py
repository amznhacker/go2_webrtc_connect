"""Command-line interface for Go2 WebRTC driver."""

import asyncio
import argparse
import json
import sys
from typing import Optional, Dict, Any
from .webrtc_driver import Go2WebRTCConnection
from .constants import WebRTCConnectionMethod, SPORT_CMD, RTC_TOPIC
from .connection_manager import get_connection_manager, ConnectionInfo
from .config import get_config_manager
from .logger import get_logger
from .exceptions import Go2WebRTCError

logger = get_logger(__name__)

class Go2CLI:
    """Command-line interface for Go2 robot control."""
    
    def __init__(self):
        self.connection_manager = get_connection_manager()
        self.config_manager = get_config_manager()
    
    def create_parser(self) -> argparse.ArgumentParser:
        """Create command-line argument parser."""
        parser = argparse.ArgumentParser(
            description="Go2 WebRTC Robot Control CLI",
            formatter_class=argparse.RawDescriptionHelpFormatter
        )
        
        # Connection options
        conn_group = parser.add_argument_group('Connection Options')
        conn_group.add_argument(
            '--method', '-m',
            choices=['ap', 'sta', 'remote'],
            default='sta',
            help='Connection method (default: sta)'
        )
        conn_group.add_argument('--ip', help='Robot IP address')
        conn_group.add_argument('--serial', '-s', help='Robot serial number')
        conn_group.add_argument('--username', '-u', help='Unitree account username')
        conn_group.add_argument('--password', '-p', help='Unitree account password')
        
        # Commands
        subparsers = parser.add_subparsers(dest='command', help='Available commands')
        
        # Status command
        status_parser = subparsers.add_parser('status', help='Get robot status')
        
        # Move command
        move_parser = subparsers.add_parser('move', help='Move robot')
        move_parser.add_argument('--x', type=float, default=0.0, help='X velocity')
        move_parser.add_argument('--y', type=float, default=0.0, help='Y velocity')
        move_parser.add_argument('--z', type=float, default=0.0, help='Z velocity')
        move_parser.add_argument('--duration', type=float, default=1.0, help='Duration in seconds')
        
        # Sport command
        sport_parser = subparsers.add_parser('sport', help='Execute sport command')
        sport_parser.add_argument('action', choices=list(SPORT_CMD.keys()), help='Sport action')
        sport_parser.add_argument('--params', help='JSON parameters for the action')
        
        # Config commands
        config_parser = subparsers.add_parser('config', help='Configuration management')
        config_subparsers = config_parser.add_subparsers(dest='config_action')
        config_subparsers.add_parser('show', help='Show current configuration')
        config_subparsers.add_parser('reset', help='Reset to default configuration')
        
        set_parser = config_subparsers.add_parser('set', help='Set configuration value')
        set_parser.add_argument('key', help='Configuration key (e.g., connection.timeout)')
        set_parser.add_argument('value', help='Configuration value')
        
        # Discovery command
        subparsers.add_parser('discover', help='Discover robots on network')
        
        return parser
    
    def get_connection_method(self, method_str: str) -> WebRTCConnectionMethod:
        """Convert string to connection method enum."""
        method_map = {
            'ap': WebRTCConnectionMethod.LocalAP,
            'sta': WebRTCConnectionMethod.LocalSTA,
            'remote': WebRTCConnectionMethod.Remote
        }
        return method_map[method_str]
    
    def create_connection_info(self, args) -> ConnectionInfo:
        """Create connection info from arguments."""
        return ConnectionInfo(
            method=self.get_connection_method(args.method),
            ip=args.ip,
            serial_number=args.serial,
            username=args.username,
            password=args.password
        )
    
    async def cmd_status(self, args) -> None:
        """Get robot status."""
        info = self.create_connection_info(args)
        
        async with self.connection_manager.get_connection(info) as conn:
            try:
                response = await conn.datachannel.pub_sub.publish_request_new(
                    RTC_TOPIC["LOW_STATE"], {}
                )
                print(json.dumps(response, indent=2))
            except Exception as e:
                print(f"Error getting status: {e}")
    
    async def cmd_move(self, args) -> None:
        """Move robot."""
        info = self.create_connection_info(args)
        
        async with self.connection_manager.get_connection(info) as conn:
            try:
                # Move command
                await conn.datachannel.pub_sub.publish_request_new(
                    RTC_TOPIC["SPORT_MOD"],
                    {
                        "api_id": SPORT_CMD["Move"],
                        "parameter": {"x": args.x, "y": args.y, "z": args.z}
                    }
                )
                print(f"Moving robot: x={args.x}, y={args.y}, z={args.z} for {args.duration}s")
                
                # Wait for duration
                await asyncio.sleep(args.duration)
                
                # Stop movement
                await conn.datachannel.pub_sub.publish_request_new(
                    RTC_TOPIC["SPORT_MOD"],
                    {"api_id": SPORT_CMD["StopMove"]}
                )
                print("Movement stopped")
                
            except Exception as e:
                print(f"Error moving robot: {e}")
    
    async def cmd_sport(self, args) -> None:
        """Execute sport command."""
        info = self.create_connection_info(args)
        
        async with self.connection_manager.get_connection(info) as conn:
            try:
                cmd_data = {"api_id": SPORT_CMD[args.action]}
                
                if args.params:
                    try:
                        params = json.loads(args.params)
                        cmd_data["parameter"] = params
                    except json.JSONDecodeError as e:
                        print(f"Invalid JSON parameters: {e}")
                        return
                
                await conn.datachannel.pub_sub.publish_request_new(
                    RTC_TOPIC["SPORT_MOD"], cmd_data
                )
                print(f"Executed sport command: {args.action}")
                
            except Exception as e:
                print(f"Error executing sport command: {e}")
    
    def cmd_config(self, args) -> None:
        """Handle configuration commands."""
        if args.config_action == 'show':
            config = self.config_manager.config
            print(json.dumps(config.__dict__, indent=2, default=str))
        
        elif args.config_action == 'reset':
            # Reset to defaults
            from .config import Go2Config
            self.config_manager._config = Go2Config()
            self.config_manager.save()
            print("Configuration reset to defaults")
        
        elif args.config_action == 'set':
            try:
                # Parse nested key (e.g., "connection.timeout")
                keys = args.key.split('.')
                value = args.value
                
                # Try to convert to appropriate type
                try:
                    if '.' in value:
                        value = float(value)
                    else:
                        value = int(value)
                except ValueError:
                    if value.lower() in ('true', 'false'):
                        value = value.lower() == 'true'
                
                # Set the value
                config = self.config_manager.config
                obj = config
                for key in keys[:-1]:
                    obj = getattr(obj, key)
                setattr(obj, keys[-1], value)
                
                self.config_manager.save()
                print(f"Set {args.key} = {value}")
                
            except Exception as e:
                print(f"Error setting configuration: {e}")
    
    async def cmd_discover(self, args) -> None:
        """Discover robots on network."""
        try:
            from .multicast_scanner import discover_ip_sn
            devices = discover_ip_sn()
            
            if devices:
                print("Discovered robots:")
                for serial, ip in devices.items():
                    print(f"  Serial: {serial}, IP: {ip}")
            else:
                print("No robots found on network")
                
        except Exception as e:
            print(f"Error during discovery: {e}")
    
    async def run(self, args=None) -> None:
        """Run CLI with given arguments."""
        parser = self.create_parser()
        parsed_args = parser.parse_args(args)
        
        if not parsed_args.command:
            parser.print_help()
            return
        
        try:
            if parsed_args.command == 'status':
                await self.cmd_status(parsed_args)
            elif parsed_args.command == 'move':
                await self.cmd_move(parsed_args)
            elif parsed_args.command == 'sport':
                await self.cmd_sport(parsed_args)
            elif parsed_args.command == 'config':
                self.cmd_config(parsed_args)
            elif parsed_args.command == 'discover':
                await self.cmd_discover(parsed_args)
            
        except Go2WebRTCError as e:
            print(f"Go2 Error: {e}")
            sys.exit(1)
        except KeyboardInterrupt:
            print("\nOperation cancelled by user")
            sys.exit(0)
        except Exception as e:
            logger.error(f"Unexpected error: {e}")
            print(f"Unexpected error: {e}")
            sys.exit(1)
        finally:
            await self.connection_manager.close()

def main():
    """Main CLI entry point."""
    cli = Go2CLI()
    asyncio.run(cli.run())

if __name__ == "__main__":
    main()