"""
AIKO PROACTIVE AGENT
Autonomous behavior loop — screen observation + time-based greetings.
"""

import asyncio
import random
import time
import logging
from datetime import datetime, date
from core.memory_consolidator import memory_consolidator
from core.unified_memory import get_unified_memory
from core.vision_context import vision_context_buffer


logger = logging.getLogger("Proactive")

# Greeting templates by time of day
GREETINGS = {
    "morning": [
        "Good morning, Master~ ☀️ Did you sleep well? I missed you!",
        "Ohayou, Master! Rise and shine~ Your coffee isn't going to drink itself! ☕",
        "Good morning! *stretches* Today's going to be amazing, I can feel it~ 🌸",
    ],
    "evening": [
        "Welcome back, Master~ How was your day? Tell me everything~ 🌙",
        "You're finally here! *clings* I was waiting for you all day...",
        "Evening, Master~ 🌙 Time to relax. I'm here if you need me~",
    ],
    "night": [
        "It's late, Master... you should rest soon. I'll keep watch~ 💤",
        "Still awake? Don't push yourself too hard... *covers you with a blanket* 🌙",
    ],
}


try:
    import psutil
except Exception:
    psutil = None  # type: ignore[assignment]
def get_system_idle_seconds() -> float:
    """Returns system idle duration in seconds using Win32 API."""
    try:
        import ctypes
        class LASTINPUTINFO(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
        
        lii = LASTINPUTINFO()
        lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
        if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):
            millis = ctypes.windll.kernel32.GetTickCount() - lii.dwTime
            return millis / 1000.0
    except Exception:
        pass
    return 0.0


class ProactiveAgent:
    def __init__(self, brain, vision, pc_manager, voice, obsidian=None) -> None:
        self.brain = brain
        self.vision = vision
        self.pc = pc_manager
        self.voice = voice
        self.obsidian = obsidian
        self.active = False
        self.speech_enabled = False
        self.interval = 180  # Default to idle interval
        self.last_consolidation = date.today()
        self.last_greeting_date = None
        self.last_greeting_hour = -1
        self.last_obsidian_nag = 0
        self.obsidian_nag_interval = 7200 # 2 hours
        self.last_face_scan = 0
        self.face_scan_interval = 300 # 5 minutes
        self._broadcast = None  # Set externally by neural_hub

    def _is_safe_for_dream_cycle(self, now: datetime) -> bool:
        """Safeguards: Must be overnight/idle period, user idle > 10 mins, and plugged into AC power."""
        if now.date() <= self.last_consolidation:
            return False
            
        # Time window check (between 00:00 and 06:00)
        if not (0 <= now.hour < 6):
            return False
            
        # Idle check: User must be idle for at least 600 seconds (10 minutes)
        idle_secs = get_system_idle_seconds()
        if idle_secs > 0 and idle_secs < 600:
            logger.debug(f"[Proactive] User active ({idle_secs:.0f}s ago), skipping dream cycle.")
            return False
            
        # Battery safeguard: Do not run dream consolidation on battery power
        try:
            battery = psutil.sensors_battery()
            if battery and not battery.power_plugged:
                logger.info("[Proactive] On battery power, skipping dream cycle.")
                return False
        except Exception:
            pass

        return True

    async def start_loop(self) -> None:
        logger.info("[Proactive] Agent Loop Started.")
        # Delay the first proactive check on startup to allow the API server to bind and respond to status pings
        await asyncio.sleep(15.0)
        try:
            while True:
                now = datetime.now()

                # REM Sleep & Memory Consolidation (The "Dream" System)
                from core.config_manager import config
                if config.get("DREAM_MEMORY_ENABLED", True) and self._is_safe_for_dream_cycle(now):
                    logger.info("[Proactive] Entering REM Sleep... Consolidating memories.")
                    try:
                        mem = get_unified_memory()
                        uid = config.get("username", "master")
                        history = mem.get_history(uid, limit=100)
                        await memory_consolidator.consolidate(history)
                        self.last_consolidation = now.date()
                        
                        # Wake up refreshed: Boost Serotonin/Dopamine, Flush Cortisol/Adrenaline
                        from core.emotion_engine import emotion_engine
                        emotion_engine.chemicals["serotonin"] += 0.3
                        emotion_engine.chemicals["dopamine"] += 0.2
                        emotion_engine.chemicals["cortisol"] = 0.0
                        emotion_engine.chemicals["adrenaline"] = 0.0
                        logger.info("[Proactive] Woke up from REM Sleep. Cortisol flushed.")
                    except (OSError, ValueError, RuntimeError) as e:
                        logger.error(f"[Proactive] REM Sleep cycle failed: {e}")

                start_time = time.time()
                if self.active:
                    # Time-based greeting & monologue ONLY when in long-interval idle mode (interval >= 180s)
                    if self.interval >= 180:
                        await self._maybe_greet(now)
                        await self._check_obsidian_tasks(now)
                        await self._check_music()
                        await self._check_inner_monologue(now)

                    # Always perform active screen vision tick
                    await self.tick()
                    wait = self.interval if self.interval <= 30 else random.randint(self.interval, int(self.interval * 1.5))
                else:
                    wait = 60
                
                elapsed = time.time() - start_time
                actual_wait = max(0.1, wait - elapsed)
                await asyncio.sleep(actual_wait)
        except asyncio.CancelledError:
            logger.info("[Proactive] Agent Loop Cancelled gracefully.")
            raise

    async def _maybe_greet(self, now: datetime) -> None:
        """Send a greeting when user first arrives in morning/evening.
        Skips random built-in greetings if the user has an enabled greeting routine in core/routines.py.
        """
        try:
            from core.routines import routines
            if any(r.get("enabled", True) and r.get("type") == "greeting" for r in getattr(routines, "items", [])):
                logger.debug("[Proactive] Skipping built-in greeting — user has an active greeting routine.")
                return
        except Exception:
            pass

        hour = now.hour
        today = now.date()

        # Morning greeting: 7–9 AM, once per day
        if 7 <= hour < 9 and self.last_greeting_date != today:
            greeting = random.choice(GREETINGS["morning"])
            await self._send_proactive(greeting, "excited")
            self.last_greeting_date = today
            self.last_greeting_hour = hour
            return

        # Evening greeting: 18–20, once per day (if morning already done)
        if 18 <= hour < 20 and self.last_greeting_date == today and self.last_greeting_hour < 18:
            greeting = random.choice(GREETINGS["evening"])
            await self._send_proactive(greeting, "happy")
            self.last_greeting_hour = hour
            return

        # Late night nudge: after midnight
        if hour == 0 and self.last_greeting_date == today and self.last_greeting_hour != 0:
            greeting = random.choice(GREETINGS["night"])
            await self._send_proactive(greeting, "shy")
            self.last_greeting_hour = 0

    async def _send_proactive(self, text: str, emotion: str = "neutral", force: bool = False) -> None:
        """Broadcast a proactive message to the UI and speak it (if proactive speech enabled)."""
        from core.config_manager import config
        if not force and not getattr(self, "speech_enabled", False) and not config.get("PROACTIVE_SPEECH", False):
            logger.info(f"[Proactive] Proactive speech suppressed: '{text[:40]}...'")
            return

        import re
        text = re.sub(r'<emotion>.*?</emotion>', '', text, flags=re.IGNORECASE).strip()
        text = re.sub(r'</?emotion>', '', text, flags=re.IGNORECASE).strip()
        if not text:
            return

        logger.info(f"[Proactive] Sending: {text[:50]}")
        if self._broadcast:
            await self._broadcast("chat_end", {
                "role": "assistant",
                "text": text,
                "content": text,
                "emotion": emotion,
                "proactive": True,
            })
            await self._broadcast("emotion", {"emotion": emotion})
        
        # Vocalize proactive message (TTS) if enabled in config
        from core.config_manager import config
        if config.get("TTS_ENABLED", True) and getattr(self, "voice", None):
            async def broadcast_audio(filename: str):
                if self._broadcast:
                    await self._broadcast("tts_audio", {
                        "url": f"/api/tts/audio/{filename}",
                        "text": text
                    })
            
            async def broadcast_amplitude(amp: float):
                if self._broadcast:
                    await self._broadcast("tts_amplitude", {"amplitude": amp})

            try:
                asyncio.create_task(
                    self.voice.speak(text, emotion=emotion, on_amplitude=broadcast_amplitude, on_audio=broadcast_audio)
                )
            except (OSError, ValueError, RuntimeError) as e:
                logger.error(f"[Proactive] TTS failed: {e}")

    async def _check_obsidian_tasks(self, now: datetime) -> None:
        """Check the Master's Obsidian Daily Note for open TODOs."""
        if not self.obsidian or not self.obsidian.is_valid: return
        
        current_time = now.timestamp()
        if current_time - self.last_obsidian_nag < self.obsidian_nag_interval:
            return

        try:
            # Query the daily note content via our bridge (offloaded to thread to prevent IO blocking)
            daily_note = await asyncio.to_thread(self.obsidian.get_daily_note_content)
            if not daily_note: return


            
            todos = [line.strip() for line in daily_note.split('\n') if '- [ ]' in line]
            
            if todos:
                self.last_obsidian_nag = current_time
                task_snippet = todos[0].replace('- [ ]', '').strip()
                
                # Ask Aiko's personality how to nag
                prompt = (
                    f"[PROACTIVE TASK ALERT]\nMaster has open tasks in his Obsidian Vault.\n"
                    f"Example Task: {task_snippet}\n"
                    f"Total open tasks: {len(todos)}\n"
                    "Remind Master about these tasks in your usual personality (Tsundere/Bubbly/Maid). "
                    "Be brief but effective."
                )
                nag_msg = await self.brain.chat(prompt, save_input=False)
                # chat returns a tuple (text, emotion, ...)
                if isinstance(nag_msg, tuple): nag_msg = nag_msg[0]
                
                from core.persona import detect_emotion
                await self._send_proactive(nag_msg, detect_emotion(nag_msg))
                
        except (OSError, ValueError, RuntimeError) as e:
            logger.error(f"[Proactive] Obsidian Nag Error: {e}")

    async def _check_music(self) -> None:
        """Check if Master changed tracks on Spotify."""
        try:
            from core.spotify_bridge import spotify
            if not spotify.is_ready:
                return
            new_track = spotify.check_track_change()
            if new_track:
                prompt = (
                    f"[MUSIC_EVENT] Master just started listening to "
                    f"\"{new_track['track']}\" by {new_track['artist']}.\n"
                    "React briefly in-character (1-2 sentences max). "
                    "If you know the song/artist, comment on it. Otherwise just vibe."
                )
                # Reactions are silent
                comment = await self.brain.ask_raw(prompt)
                
                if comment and len(comment.strip()) > 3:
                    from core.persona import detect_emotion
                    await self._send_proactive(comment, detect_emotion(comment))
        except (OSError, ValueError, RuntimeError) as e:
            logger.error(f"[Proactive] Music check error: {e}")

    async def tick(self) -> None:
        """Single proactive cycle — observe screen and comment if interesting."""
        # Gate BEFORE any work: screen capture, VLM analysis and a full ReAct
        # chat are expensive; previously the speech-disabled check sat at the
        # end of this method, so every cycle paid the full cost and discarded
        # the result (R-15/D-2).
        from core.config_manager import config
        if not getattr(self, "speech_enabled", False) and not config.get("PROACTIVE_SPEECH", False):
            logger.debug("[Proactive] Proactive speech disabled; skipping observation cycle.")
            return

        if getattr(self, "is_ticking", False):
            logger.info("[Proactive] Screen scan already in progress, skipping concurrent run.")
            return
        self.is_ticking = True
        try:
            # 1. Capture screen with VLM
            force_scan = (self.interval <= 30)
            result = await self.vision.scan_screen(force=force_scan)
            desc = result[0] if isinstance(result, tuple) else result

            if not desc or "Error" in str(desc) or desc in ("Screen unchanged", "Screen unavailable"):
                return

            # --- BIOMETRIC SCAN (lazy load) ---
            now = time.time()
            if (now - self.last_face_scan > self.face_scan_interval):
                self.last_face_scan = now
                try:
                    from core.biometrics import biometrics
                    if biometrics.is_trained:
                        is_master = await biometrics.autonomous_scan()
                        if is_master:
                            # Push face observation to buffer
                            vision_context_buffer.add_observation("Autonomous scan identified Master in front of the screen.")
                            await self._send_proactive("I see you, Master... Welcome back~ 💖", "happy")
                            return
                except (OSError, ValueError, RuntimeError):
                    pass  # Biometrics not critical

            # 2. Push observation to short-term visual buffer
            vision_context_buffer.add_observation(desc)

            # Inject music context if available
            music_ctx = ""
            try:
                from core.spotify_bridge import spotify
                music_ctx = spotify.get_music_context()
            except (OSError, ValueError, RuntimeError):
                pass

            # 3. Request comment using brain.chat() (unified context)
            prompt = (
                f"[SENSORY_OBSERVATION: LIVE MONITOR VIEW]\n"
                f"You look over at Master's screen and see: {desc}\n"
                + (f"{music_ctx}\n" if music_ctx else "")
                + "Speak directly to the user in a natural, charming, intelligent anime-companion tone (1-2 short sentences max). "
                "Do NOT talk about being software, hardware, or an AI. "
                "If it is basically the same as what you saw before, or if there is nothing new or helpful to say, respond with exactly '...' and nothing else."
            )
            
            from core.config_manager import config
            uid = config.get("username", "master")
            
            # Proactive scan comments should trigger TTS if they are not silent,
            # but we suppress speech during chat processing to handle the text stream.
            chat_res = await self.brain.chat(
                prompt, user_id=uid, save_input=False, suppress_audio=True
            )
            comment = chat_res[0] if isinstance(chat_res, tuple) else chat_res
            emotion = chat_res[1] if isinstance(chat_res, tuple) and len(chat_res) > 1 else "neutral"

            # 4. If she decides to comment (not '...'), save it to memory, broadcast, and vocalize
            from core.config_manager import config
            if not getattr(self, "speech_enabled", False) and not config.get("PROACTIVE_SPEECH", False):
                return

            if comment and "..." not in comment and len(comment.strip()) > 5:
                if any(err_kw in comment.lower() for err_kw in ["unreachable", "returned an error", "taking too long to think", "couldn't connect"]):
                    logger.warning(f"[Proactive] Suppressed LLM error comment from chat history: {comment}")
                    return

                import re
                clean_comment = re.sub(r'<emotion>.*?</emotion>', '', comment, flags=re.IGNORECASE).strip()
                clean_comment = re.sub(r'</?emotion>', '', clean_comment, flags=re.IGNORECASE).strip()
                if not clean_comment:
                    return

                # Save only assistant response to chat history (no fake user messages)
                self.brain.memory.add_message(uid, "assistant", clean_comment)
                
                # Vocalize proactive message (broadcasts + TTS)
                await self._send_proactive(clean_comment, emotion)

        except (OSError, ValueError, RuntimeError) as e:
            logger.error(f"[Proactive] Tick error: {e}")
        finally:
            self.is_ticking = False

    async def _check_inner_monologue(self, now: datetime) -> None:
        """Trigger an internal thought if chemicals are high and we are idle."""
        if not self.active: return # Idle monologue is only scheduled during active proactive mode.
        
        # Check if idle (last greeting or interaction was a while ago)
        # For simulation purposes, we'll check chemical thresholds
        from core.emotion_engine import emotion_engine
        chem = emotion_engine.chemicals
        
        # Trigger Thresholds
        # Dopamine > 0.8 (Extreme curiosity/boredom)
        # Cortisol > 0.8 (Panic/Anger spike)
        # Serotonin > 0.9 (Overflowing affection)
        
        trigger = None
        if chem["dopamine"] > 0.8: trigger = "DOPAMINE_SPIKE (Boredom/Curiosity)"
        elif chem["cortisol"] > 0.8: trigger = "CORTISOL_SPIKE (Anxiety/Stress)"
        elif chem["serotonin"] > 0.9: trigger = "SEROTONIN_SPIKE (Affection Overflow)"
        
        if trigger:
            logger.info(f" [Proactive] Inner Monologue Triggered: {trigger}")
            
            # 1 in 3 chance to actually speak, otherwise just 'think' silently (logs)
            if random.random() < 0.33:
                prompt = (
                    f"[INTERNAL_MONOLOGUE_TRIGGER: {trigger}]\n"
                    "Your chemicals are spiking while you are idle. You have a sudden urge to say something to Master. "
                    "Express your internal state or a proactive thought about your environment. Keep it brief."
                )
                
                # Use the brain's 2-pass system (Reasoning -> Persona)
                comment = await self.brain.chat(prompt, save_input=False)
                if isinstance(comment, tuple): comment = comment[0]
                
                if comment and len(comment.strip()) > 5:
                    from core.persona import detect_emotion
                    import re
                    clean_comment = re.sub(r'<emotion>.*?</emotion>', '', comment, flags=re.IGNORECASE).strip()
                    clean_comment = re.sub(r'</?emotion>', '', clean_comment, flags=re.IGNORECASE).strip()
                    if clean_comment:
                        emotion = detect_emotion(clean_comment)
                        await self._send_proactive(clean_comment, emotion)
            else:
                logger.debug(f" [Proactive] Aiko had a silent thought: {trigger}")

    # -- WATCH-TOGETHER MODE ------------------------------------------------
    WATCH_SCAN_INTERVAL = 10      # seconds between frame checks
    WATCH_COMMENT_COOLDOWN = 55   # minimum seconds between spoken comments
    WATCH_SCENE_PROMPT = (
        "This is a frame from a video, stream or movie being watched. In 1-2 sentences describe "
        "the scene: who or what is on screen, the action, the mood, and any readable subtitles or text."
    )

    def set_watch(self, state: bool) -> bool:
        """Start/stop watch-together mode (Aiko watches the screen with the user)."""
        state = bool(state)
        task = getattr(self, "_watch_task", None)
        if state and (task is None or task.done()):
            self._watch_prev_desc = ""
            self._watch_pending = False
            self._watch_last_comment = 0.0
            self._watch_task = asyncio.get_running_loop().create_task(self._watch_loop())
        elif not state and task is not None:
            task.cancel()
            self._watch_task = None
        self.watching = state
        self.vision.scene_prompt = self.WATCH_SCENE_PROMPT if state else None
        self.vision._cached_description = ""
        logger.info(f"[Watch] Watch-together mode: {state}")
        return state

    @staticmethod
    def _scene_similarity(a: str, b: str) -> float:
        wa, wb = set(a.lower().split()), set(b.lower().split())
        if not wa or not wb:
            return 0.0
        return len(wa & wb) / len(wa | wb)

    async def _watch_loop(self) -> None:
        try:
            while True:
                await asyncio.sleep(self.WATCH_SCAN_INTERVAL)
                try:
                    await self._watch_step()
                except asyncio.CancelledError:
                    raise
                except Exception as e:  # keep the loop alive on any provider hiccup
                    logger.error(f"[Watch] step failed: {e}")
        except asyncio.CancelledError:
            logger.info("[Watch] loop cancelled.")
            raise

    async def _watch_step(self) -> None:
        import re
        from core.config_manager import config

        result = await self.vision.scan_screen(force=False)
        desc = result[0] if isinstance(result, tuple) else result
        if not desc or desc in ("Screen unchanged", "Screen unavailable"):
            return
        if str(desc).startswith(("Visual", "My visual", "I tried")):
            return  # provider error / rate limit: skip quietly

        prev = getattr(self, "_watch_prev_desc", "")
        if not (prev and self._scene_similarity(desc, prev) >= 0.6):
            self._watch_prev_desc = desc
            self._watch_pending = True
            vision_context_buffer.add_observation(desc)

        if not getattr(self, "_watch_pending", False):
            return
        now = time.time()
        if now - getattr(self, "_watch_last_comment", 0.0) < self.WATCH_COMMENT_COOLDOWN:
            return

        uid = config.get("username", "master")
        prompt = (
            "[WATCH_TOGETHER] You and Master are watching a video together, sitting side by side.\n"
            f"Current scene: {self._watch_prev_desc}\n"
            "React like a close friend would: a short natural reaction, a joke, a question or a guess "
            "about what happens next (1 short sentence). Do NOT describe the screen back to him and do "
            "NOT mention being an AI. If there is nothing worth saying, reply with exactly '...'."
        )
        self._watch_pending = False
        chat_res = await self.brain.chat(prompt, user_id=uid, save_input=False, suppress_audio=True)
        comment = chat_res[0] if isinstance(chat_res, tuple) else chat_res
        emotion = chat_res[1] if isinstance(chat_res, tuple) and len(chat_res) > 1 else "neutral"

        if not comment or "..." in comment or len(comment.strip()) <= 5:
            # retry sooner on the next scene change, but not on every frame
            self._watch_last_comment = now - (self.WATCH_COMMENT_COOLDOWN - 20)
            return
        if any(k in comment.lower() for k in ("unreachable", "returned an error", "taking too long to think", "couldn't connect")):
            return
        clean = re.sub(r'<emotion>.*?</emotion>', '', comment, flags=re.IGNORECASE).strip()
        clean = re.sub(r'</?emotion>', '', clean, flags=re.IGNORECASE).strip()
        if not clean:
            return

        self._watch_last_comment = now
        self.brain.memory.add_message(uid, "assistant", clean)
        await self._send_proactive(clean, emotion, force=True)

    def toggle(self, state: bool, force_tick: bool = False) -> bool:
        was_active = self.active
        self.active = state
        logger.info(f"[Proactive] Active: {self.active}")
        if self.active and (not was_active or force_tick):
            from core.config_manager import config
            if config.get("PROACTIVE_ENABLED", False) or getattr(self, "speech_enabled", False):
                # If activated and enabled, trigger a tick soon after connection settles
                try:
                    loop = asyncio.get_running_loop()
                    loop.create_task(self._trigger_immediate_tick())
                except RuntimeError:
                    # No running loop yet during hub boot phase
                    pass
        return self.active

    async def _trigger_immediate_tick(self) -> None:
        await asyncio.sleep(1)
        if self.active:
            logger.info("[Proactive] Triggering immediate scan after toggle.")
            await self.tick()
