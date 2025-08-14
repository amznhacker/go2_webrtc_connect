import asyncio
import json
import sys
from typing import Optional, Dict, Any, Union
from aiortc import RTCPeerConnection, RTCSessionDescription, RTCIceServer, RTCConfiguration
from aiortc.contrib.media import MediaPlayer
from .unitree_auth import send_sdp_to_local_peer, send_sdp_to_remote_peer
from .webrtc_datachannel import WebRTCDataChannel
from .webrtc_audio import WebRTCAudioChannel
from .webrtc_video import WebRTCVideoChannel
from .constants import DATA_CHANNEL_TYPE, WebRTCConnectionMethod
from .util import fetch_public_key, fetch_token, fetch_turn_server_info, print_status
from .multicast_scanner import discover_ip_sn
from .config import get_config
from .logger import get_logger
from .exceptions import ConnectionError, AuthenticationError, DeviceNotFoundError, TimeoutError, ValidationError

logger = get_logger(__name__)

class Go2WebRTCConnection:
    def __init__(
        self, 
        connectionMethod: WebRTCConnectionMethod, 
        serialNumber: Optional[str] = None, 
        ip: Optional[str] = None, 
        username: Optional[str] = None, 
        password: Optional[str] = None
    ) -> None:
        self.pc: Optional[RTCPeerConnection] = None
        self.sn: Optional[str] = serialNumber
        self.ip: Optional[str] = ip
        self.connectionMethod: WebRTCConnectionMethod = connectionMethod
        self.isConnected: bool = False
        self.token: str = ""
        self.public_key: Optional[str] = None
        self.datachannel: Optional[WebRTCDataChannel] = None
        self.audio: Optional[WebRTCAudioChannel] = None
        self.video: Optional[WebRTCVideoChannel] = None
        self._config = get_config().connection
        
        # Validate inputs
        self._validate_connection_params()
        
        # Initialize token if credentials provided
        if username and password:
            try:
                self.token = fetch_token(username, password)
            except Exception as e:
                raise AuthenticationError(f"Failed to authenticate: {e}")

    def _validate_connection_params(self) -> None:
        """Validate connection parameters."""
        if self.connectionMethod == WebRTCConnectionMethod.Remote:
            if not self.sn:
                raise ValidationError("Serial number is required for remote connection")
        elif self.connectionMethod == WebRTCConnectionMethod.LocalSTA:
            if not self.ip and not self.sn:
                raise ValidationError("Either IP address or serial number is required for LocalSTA connection")
    
    async def connect(self) -> None:
        """Connect to Go2 robot with error handling and timeout."""
        try:
            logger.info("Starting WebRTC connection")
            print_status("WebRTC connection", "🟡 started")
            
            if self.connectionMethod == WebRTCConnectionMethod.Remote:
                await self._connect_remote()
            elif self.connectionMethod == WebRTCConnectionMethod.LocalSTA:
                await self._connect_local_sta()
            elif self.connectionMethod == WebRTCConnectionMethod.LocalAP:
                await self._connect_local_ap()
            
            logger.info("WebRTC connection established successfully")
            
        except asyncio.TimeoutError:
            raise TimeoutError(f"Connection timed out after {self._config.timeout} seconds")
        except Exception as e:
            logger.error(f"Connection failed: {e}")
            await self.disconnect()
            raise ConnectionError(f"Failed to connect: {e}")
    
    async def _connect_remote(self) -> None:
        """Connect using remote TURN server."""
        try:
            self.public_key = fetch_public_key()
            turn_server_info = fetch_turn_server_info(self.sn, self.token, self.public_key)
            await asyncio.wait_for(
                self.init_webrtc(turn_server_info), 
                timeout=self._config.timeout
            )
        except Exception as e:
            raise ConnectionError(f"Remote connection failed: {e}")
    
    async def _connect_local_sta(self) -> None:
        """Connect using local STA mode."""
        try:
            if not self.ip and self.sn:
                await self._discover_ip()
            
            await asyncio.wait_for(
                self.init_webrtc(ip=self.ip), 
                timeout=self._config.timeout
            )
        except Exception as e:
            raise ConnectionError(f"Local STA connection failed: {e}")
    
    async def _connect_local_ap(self) -> None:
        """Connect using local AP mode."""
        try:
            self.ip = "192.168.12.1"
            await asyncio.wait_for(
                self.init_webrtc(ip=self.ip), 
                timeout=self._config.timeout
            )
        except Exception as e:
            raise ConnectionError(f"Local AP connection failed: {e}")
    
    async def _discover_ip(self) -> None:
        """Discover IP address using multicast scanner."""
        try:
            discovered_ip_sn_addresses = discover_ip_sn()
            
            if not discovered_ip_sn_addresses:
                raise DeviceNotFoundError("No devices found on the network. Provide an IP address instead.")
            
            if self.sn not in discovered_ip_sn_addresses:
                raise DeviceNotFoundError(f"Serial number {self.sn} not found on network. Available: {list(discovered_ip_sn_addresses.keys())}")
            
            self.ip = discovered_ip_sn_addresses[self.sn]
            logger.info(f"Discovered IP {self.ip} for serial number {self.sn}")
            
        except Exception as e:
            raise DeviceNotFoundError(f"Device discovery failed: {e}")
    
    async def disconnect(self) -> None:
        """Disconnect from Go2 robot with proper cleanup."""
        try:
            logger.info("Disconnecting WebRTC connection")
            
            # Close data channels
            if self.datachannel:
                try:
                    await self.datachannel.close()
                except Exception as e:
                    logger.warning(f"Error closing datachannel: {e}")
            
            # Close peer connection
            if self.pc:
                try:
                    await self.pc.close()
                except Exception as e:
                    logger.warning(f"Error closing peer connection: {e}")
                finally:
                    self.pc = None
            
            self.isConnected = False
            print_status("WebRTC connection", "🔴 disconnected")
            logger.info("WebRTC connection disconnected successfully")
            
        except Exception as e:
            logger.error(f"Error during disconnect: {e}")
            # Ensure we mark as disconnected even if cleanup fails
            self.isConnected = False
            self.pc = None

    async def reconnect(self) -> None:
        """Reconnect to Go2 robot."""
        try:
            logger.info("Reconnecting to Go2 robot")
            await self.disconnect()
            await asyncio.sleep(1)  # Brief pause before reconnecting
            await self.connect()
            print_status("WebRTC connection", "🟢 reconnected")
            logger.info("Reconnection successful")
        except Exception as e:
            logger.error(f"Reconnection failed: {e}")
            raise ConnectionError(f"Reconnection failed: {e}")

    def create_webrtc_configuration(
        self, 
        turn_server_info: Optional[Dict[str, Any]], 
        stunEnable: bool = True, 
        turnEnable: bool = True
    ) -> RTCConfiguration:
        ice_servers = []

        if turn_server_info:
            username = turn_server_info.get("user")
            credential = turn_server_info.get("passwd")
            turn_url = turn_server_info.get("realm")
            
            if username and credential and turn_url:
                if turnEnable:
                    ice_servers.append(
                        RTCIceServer(
                            urls=[turn_url],
                            username=username,
                            credential=credential
                        )
                    )
                if stunEnable:
                    # Use Google's public STUN server
                    stun_url = "stun:stun.l.google.com:19302"
                    ice_servers.append(
                        RTCIceServer(
                            urls=[stun_url]
                        )
                    )
            else:
                raise ValueError("Invalid TURN server information")
        
        configuration = RTCConfiguration(
            iceServers=ice_servers
        )
        
        return configuration

    async def init_webrtc(
        self, 
        turn_server_info: Optional[Dict[str, Any]] = None, 
        ip: Optional[str] = None
    ) -> None:
        configuration = self.create_webrtc_configuration(turn_server_info)
        self.pc = RTCPeerConnection(configuration)


        self.datachannel = WebRTCDataChannel(self, self.pc)

        self.audio = WebRTCAudioChannel(self.pc, self.datachannel)
        self.video = WebRTCVideoChannel(self.pc, self.datachannel)

        @self.pc.on("icegatheringstatechange")
        async def on_ice_gathering_state_change():
            state = self.pc.iceGatheringState
            if state == "new":
                print_status("ICE Gathering State", "🔵 new")
            elif state == "gathering":
                print_status("ICE Gathering State", "🟡 gathering")
            elif state == "complete":
                print_status("ICE Gathering State", "🟢 complete")


        @self.pc.on("iceconnectionstatechange")
        async def on_ice_connection_state_change():
            state = self.pc.iceConnectionState
            if state == "checking":
                print_status("ICE Connection State", "🔵 checking")
            elif state == "completed":
                print_status("ICE Connection State", "🟢 completed")
            elif state == "failed":
                print_status("ICE Connection State", "🔴 failed")
            elif state == "closed":
                print_status("ICE Connection State", "⚫ closed")


        @self.pc.on("connectionstatechange")
        async def on_connection_state_change():
            state = self.pc.connectionState
            if state == "connecting":
                print_status("Peer Connection State", "🔵 connecting")
            elif state == "connected":
                self.isConnected= True
                print_status("Peer Connection State", "🟢 connected")
            elif state == "closed":
                self.isConnected= False
                print_status("Peer Connection State", "⚫ closed")
            elif state == "failed":
                print_status("Peer Connection State", "🔴 failed")
        
        @self.pc.on("signalingstatechange")
        async def on_signaling_state_change():
            state = self.pc.signalingState
            if state == "stable":
                print_status("Signaling State", "🟢 stable")
            elif state == "have-local-offer":
                print_status("Signaling State", "🟡 have-local-offer")
            elif state == "have-remote-offer":
                print_status("Signaling State", "🟡 have-remote-offer")
            elif state == "closed":
                print_status("Signaling State", "⚫ closed")
        
        @self.pc.on("track")
        async def on_track(track):
            logger.info("Track received: %s", track.kind)

            if track.kind == "video":
                #await for the first frame, #ToDo make the code more nicer
                frame = await track.recv()
                await self.video.track_handler(track)
                
            if track.kind == "audio":
                frame = await track.recv()
                while True:
                    frame = await track.recv()
                    await self.audio.frame_handler(frame)

        logger.info("Creating offer...")
        offer = await self.pc.createOffer()
        await self.pc.setLocalDescription(offer)

        if self.connectionMethod == WebRTCConnectionMethod.Remote:
            peer_answer_json = await self.get_answer_from_remote_peer(self.pc, turn_server_info)
        elif self.connectionMethod == WebRTCConnectionMethod.LocalSTA or self.connectionMethod == WebRTCConnectionMethod.LocalAP:
            peer_answer_json = await self.get_answer_from_local_peer(self.pc, self.ip)

        if peer_answer_json is None:
            raise ConnectionError("Could not get SDP from the peer. Check if the Go2 is switched on")
        
        try:
            peer_answer = json.loads(peer_answer_json)
        except json.JSONDecodeError as e:
            raise ConnectionError(f"Invalid SDP response format: {e}")
        
        if peer_answer.get('sdp') == "reject":
            raise ConnectionError("Go2 is connected by another WebRTC client. Close your mobile APP and try again.")

        remote_sdp = RTCSessionDescription(sdp=peer_answer['sdp'], type=peer_answer['type']) 
        await self.pc.setRemoteDescription(remote_sdp)
   
        await self.datachannel.wait_datachannel_open()

    
    async def get_answer_from_remote_peer(
        self, 
        pc: RTCPeerConnection, 
        turn_server_info: Dict[str, Any]
    ) -> Optional[str]:
        sdp_offer = pc.localDescription

        sdp_offer_json = {
            "id": "",
            "turnserver": turn_server_info,
            "sdp": sdp_offer.sdp,
            "type": sdp_offer.type,
            "token": self.token
        }

        logger.debug("Local SDP created: %s", sdp_offer_json)

        peer_answer_json = send_sdp_to_remote_peer(self.sn, json.dumps(sdp_offer_json), self.token, self.public_key)

        return peer_answer_json

    async def get_answer_from_local_peer(
        self, 
        pc: RTCPeerConnection, 
        ip: str
    ) -> Optional[str]:
        sdp_offer = pc.localDescription

        sdp_offer_json = {
            "id": "STA_localNetwork" if self.connectionMethod == WebRTCConnectionMethod.LocalSTA else "",
            "sdp": sdp_offer.sdp,
            "type": sdp_offer.type,
            "token": self.token
        }

        peer_answer_json = send_sdp_to_local_peer(ip, json.dumps(sdp_offer_json))

        return peer_answer_json


