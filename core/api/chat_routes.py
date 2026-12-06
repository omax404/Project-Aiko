"""
core/api/chat_routes.py
───────────────────────
Synchronous chat API, user data purge, and WebRTC signaling handlers for Aiko Neural Hub.
"""
import asyncio
import json
import logging
import os
from datetime import datetime
from aiohttp import web

from core.api.auth import get_request_user
from core.api.hub_state import hub
from core.api.broadcast import broadcast_event
from core.api.schemas import ChatRequest
from core.cognition.persona import detect_emotion
from core.structured_logger import system_logger
from core.api.security_helpers import _sanitize_input

logger = logging.getLogger("ChatRoutes")


async def handle_chat_api(req):
    """Synchronous API for Bots (Discord/Telegram)."""
    try:
        data = await req.json()
        validated = ChatRequest(**data)
    except json.JSONDecodeError as e:
        return web.json_response({"error": f"Invalid JSON: {e}"}, status=400)
    except (TypeError, ValueError) as e:
        return web.json_response({"error": f"Validation error: {e}"}, status=400)
    except KeyError as e:
        return web.json_response({"error": f"Missing field: {e}"}, status=400)

    user_payload = get_request_user(req)
    auth_user = user_payload.get("sub", "")
    is_admin = bool(user_payload.get("is_admin", False))
    if user_payload.get("token_type") == "satellite" and auth_user.startswith("satellite:"):
        # Partition upstream users inside the satellite's own identity namespace.
        chat_uid = f"{auth_user}:{validated.user_id or 'anonymous'}"
    else:
        chat_uid = auth_user if (auth_user and not is_admin) else (validated.session_id or validated.user_id or auth_user or hub.user_id)

    # === SECURITY GATE ===
    sanitized_message, is_safe, rejection_reason = _sanitize_input(validated.message or "")
    if not is_safe:
        system_logger.warning(
            f"SECURITY_REJECT: user={chat_uid} reason={rejection_reason}"
        )
        return web.json_response(
            {
                "error": "Message rejected by security policy.",
                "code": "SECURITY_VIOLATION",
                "detail": rejection_reason,
            },
            status=400,
        )
    # === END SECURITY GATE ===

    try:
        if not sanitized_message and not validated.attachments:
            return web.json_response({"error": "Empty message"}, status=400)

        await broadcast_event("state", {"thinking": True, "source": "api"})
        from core.integrations.star_office import sync_star_office
        await sync_star_office("researching", f"Thinking about: {sanitized_message[:20]}...")

        chat_res = await hub.brain.chat(
            sanitized_message,
            user_id=chat_uid,
            initial_images=validated.attachments,
            is_admin=is_admin
        )
        reply = chat_res[0]
        gif_url = chat_res[5] if len(chat_res) > 5 else None
        emotion = detect_emotion(reply)

        audio_filename = None
        if hub.config.get("TTS_ENABLED", True):
            async def _on_audio(fname):
                nonlocal audio_filename
                audio_filename = fname
            try:
                await hub.voice_engine.speak(reply, emotion=emotion, on_audio=_on_audio)
            except (AttributeError, OSError) as e:
                logger.warning(f"TTS generation failed: {e}")

        await broadcast_event("state", {"thinking": False})
        await sync_star_office("idle", "Waiting for command...")

        audio_url = None
        if audio_filename:
            from core.api.auth import sign_private_resource
            expires, signature = sign_private_resource("tts", audio_filename)
            audio_url = f"{req.scheme}://{req.host}/api/tts/audio/{audio_filename}?exp={expires}&sig={signature}"

        return web.json_response({
            "response": reply,
            "emotion": emotion,
            "gif_url": gif_url,
            # Derive from the actual request instead of hardcoding 8000: the hub
            # binds the first free port in 8000..8049, so a static URL 404s on any
            # other port (common when 8000 is already taken).
            "audio_url": audio_url,
            "audio_path": os.path.join(os.getcwd(), "data", "voices", audio_filename) if audio_filename else None,
            "timestamp": datetime.now().isoformat()
        })
    except AttributeError as e:
        logger.error(f"Chat API brain not initialized: {e}")
        return web.json_response({"error": "Neural Hub not ready"}, status=503)
    except asyncio.TimeoutError:
        logger.error("Chat API timeout")
        return web.json_response({"error": "Request timed out"}, status=504)
    except (OSError, ConnectionError) as e:
        logger.error(f"Chat API network error: {e}")
        return web.json_response({"error": f"Network error: {e}"}, status=502)


async def handle_purge(req):
    user_id = None
    try:
        data = await req.json()
        user_id = data.get("user_id")
    except (json.JSONDecodeError, TypeError, KeyError):
        pass

    user_payload = get_request_user(req)
    auth_user = user_payload.get("sub", "")
    is_admin = bool(user_payload.get("is_admin", False))
    if not is_admin and auth_user:
        user_id = auth_user

    try:
        if hasattr(hub.memory, "purge_user_data"):
            hub.memory.purge_user_data(user_id)
        else:
            hub.memory.clear_memory(user_id)
        await broadcast_event("state", {"info": "SYSTEM_PURGE_COMPLETE"})
        return web.json_response({"status": "success"})
    except AttributeError as e:
        logger.error(f"Purge memory error: {e}")
        return web.json_response({"error": "Memory not initialized"}, status=503)
    except (OSError, json.JSONDecodeError) as e:
        logger.error(f"Purge I/O error: {e}")
        return web.json_response({"error": f"Failed to purge: {e}"}, status=500)


async def handle_webrtc_offer(req):
    """Handle WebRTC SDP offer from mobile client."""
    from aiortc import RTCPeerConnection, RTCSessionDescription
    user_claims = get_request_user(req)
    try:
        params = await req.json()
        offer = RTCSessionDescription(sdp=params["sdp"], type=params["type"])

        pc = RTCPeerConnection()
        
        # Keep pc referenced globally to avoid garbage collection
        if not hasattr(hub, "_webrtc_pcs"):
            hub._webrtc_pcs = set()
        hub._webrtc_pcs.add(pc)

        @pc.on("datachannel")
        def on_datachannel(channel):
            from core.api.broadcast import webrtc_channels
            webrtc_channels.add(channel)

            @channel.on("close")
            def on_close():
                from core.api.broadcast import webrtc_channels
                webrtc_channels.discard(channel)

            @channel.on("message")
            async def on_message(message):
                try:
                    data = json.loads(message)
                    m_type = data.get("type")
                    
                    if m_type == "chat":
                        text = data.get("text", "")
                        text, is_safe, reason = _sanitize_input(text if isinstance(text, str) else "")
                        if not is_safe:
                            channel.send(json.dumps({"type": "error", "code": "SECURITY_VIOLATION", "message": reason}))
                            return
                        async def webrtc_sentence_callback(sentence, emotion="neutral", suppress_audio=False):
                            try:
                                channel.send(json.dumps({
                                    "type": "chat_token",
                                    "token": sentence,
                                    "text": sentence,
                                    "emotion": emotion
                                }))
                            except Exception as ex:
                                logger.error(f"Failed to send WebRTC chat token: {ex}")
                                
                        try:
                            chat_res = await hub.brain.chat(
                                text,
                                user_id=user_claims.get("sub", hub.user_id),
                                on_sentence=webrtc_sentence_callback,
                                is_admin=user_claims.get("is_admin") is True,
                            )
                            reply = chat_res[0]
                            active_emotion = chat_res[1]
                            
                            channel.send(json.dumps({
                                "type": "chat_end",
                                "role": "assistant",
                                "text": reply,
                                "content": reply,
                                "emotion": active_emotion
                            }))
                        except Exception as ex:
                            logger.error(f"WebRTC brain chat error: {ex}")
                            channel.send(json.dumps({
                                "type": "error",
                                "message": str(ex)
                            }))
                            
                    elif m_type == "ping":
                        channel.send(json.dumps({"type": "pong"}))
                        
                except Exception as ex:
                    logger.error(f"WebRTC data message parse error: {ex}")

        @pc.on("connectionstatechange")
        async def on_connectionstatechange():
            if pc.connectionState in ["failed", "closed"]:
                await pc.close()
                if hasattr(hub, "_webrtc_pcs"):
                    hub._webrtc_pcs.discard(pc)

        await pc.setRemoteDescription(offer)
        answer = await pc.createAnswer()
        await pc.setLocalDescription(answer)

        return web.json_response({
            "sdp": pc.localDescription.sdp,
            "type": pc.localDescription.type
        })
    except Exception as e:
        logger.error(f"WebRTC offer handling failed: {e}")
        return web.json_response({"error": str(e)}, status=500)
