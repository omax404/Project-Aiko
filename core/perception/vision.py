"""
AIKO VISION ENGINE (LOCAL)
Analysis of screens and images using local on-device MiniCPM-V 4.6.
"""
from __future__ import annotations

import os
import sys
import time
import asyncio
import io
import logging
from typing import Optional, Union, Tuple
try:
    from PIL import Image, ImageDraw, ImageFont, ImageChops, ImageStat
    PIL_AVAILABLE = True
except Exception:
    Image = ImageDraw = ImageFont = ImageChops = ImageStat = None
    PIL_AVAILABLE = False
try:
    import numpy as np
except Exception:
    np = None
from core.utils import retry
from core.config_manager import config

logger = logging.getLogger("Vision")

class VisionEngine:
    def __init__(self) -> None:
        self.ready = False
        self.error_msg = None
        self.processor = None
        self.model = None
        self.device = "cpu"
        self.camera = None  # Persistent DXCAM instance for GPU direct frame grabbing
        self._prev_image = None  # Cached last screenshot for difference checking
        self._video_cap = None
        self._cached_description = ""


    def release_resources(self):
        """Release any persistent hardware camera channels."""
        if hasattr(self, "_video_cap") and self._video_cap is not None:
            try:
                self._video_cap.release()
            except Exception:
                pass
            self._video_cap = None

    def __del__(self):
        self.release_resources()

        
    async def load_model(self) -> None:
        """Prepare local vision fallback using Ollama (replacing HF BLIP)."""
        logger.info("Initializing Local Ollama Vision Fallback.")
        self.ready = True
        
    async def ingest_document(self, file_path: str) -> bool:
        """Analyze document/image using Ollama local vision."""
        if not os.path.exists(file_path): return False
        try:
            # We treat vision ingestion as a local-only or cloud-first task
            description = await self.analyze_file(file_path)
            return True if description else False
        except Exception: return False

    def _capture_sync(self) -> Union[Image.Image, str, None]:
        """Synchronous screen capture using DXCAM (DXGI/DirectX) or PyAutoGUI fallback."""
        from core.desktop_utils import use_interactive_desktop
        
        try:
            with use_interactive_desktop():
                # 1. Try DXCAM on Windows for sub-10ms direct GPU capture
                if sys.platform == "win32":
                    try:
                        import dxcam
                        if self.camera is None:
                            self.camera = dxcam.create()
                        
                        # dxcam.grab() returns None if screen hasn't changed.
                        # Try a few times with tiny sleeps to grab the latest frame.
                        frame = None
                        for _ in range(5):
                            frame = self.camera.grab()
                            if frame is not None:
                                break
                            time.sleep(0.02)
                        
                        if frame is not None:
                            # Convert DXCAM's RGB numpy array to PIL Image
                            return Image.fromarray(frame)
                    except (ImportError, RuntimeError, OSError, ValueError) as dx_err:
                        logger.warning(f"DXCAM capture failed: {dx_err}. Falling back to PyAutoGUI.")
                
                # 2. Cross-platform / Windows GDI fallback
                try:
                    import pyautogui
                    return pyautogui.screenshot()
                except OSError as py_err:
                    if "screen grab failed" in str(py_err).lower():
                        logger.info("[Vision] Screen capture offline (session locked or display sleep).")
                        return "offline"
                    logger.error(f"PyAutoGUI screen capture failed: {py_err}")
                except (ImportError, RuntimeError, ValueError) as py_err:
                    logger.error(f"PyAutoGUI screen capture failed: {py_err}")
                    
                # 3. Last resort fallback
                try:
                    from PIL import ImageGrab
                    return ImageGrab.grab()
                except OSError as grab_err:
                    if "screen grab failed" in str(grab_err).lower():
                        logger.info("[Vision] PIL Screen capture offline (session locked or display sleep).")
                        return "offline"
                    logger.error(f"PIL ImageGrab fallback failed: {grab_err}")
                except (ImportError, RuntimeError, ValueError) as grab_err:
                    logger.error(f"PIL ImageGrab fallback failed: {grab_err}")
            
            # Fall back to a black frame if no method succeeded
            return Image.new("RGB", (1920, 1080), (0, 0, 0))
        except Exception as e:
            logger.error(f"[Vision] Ultimate screen capture failure: {e}")
            return Image.new("RGB", (1920, 1080), (0, 0, 0))

    def draw_coordinate_grid(self, image: Image.Image, step: int = 100) -> Image.Image:
        """Draw a semi-transparent pink coordinate grid with labels on the screen capture."""
        grid_img = image.copy()
        draw = ImageDraw.Draw(grid_img, "RGBA")
        width, height = grid_img.size

        try:
            font = ImageFont.load_default()
        except (OSError, PermissionError, RuntimeError, TypeError, ValueError):
            font = None

        line_color = (236, 72, 153, 50)     # Pink lines (alpha 50)
        text_color = (255, 255, 255, 220)   # White text (alpha 220)
        bg_box_color = (15, 23, 42, 160)    # Dark background box (alpha 160)

        # Draw vertical lines & tick labels
        for x in range(0, width, step):
            draw.line([(x, 0), (x, height)], fill=line_color, width=1)
            # Top x-labels
            draw.rectangle([x - 20, 10, x + 20, 24], fill=bg_box_color)
            draw.text((x - 10, 11), f"{x}", fill=text_color, font=font)
            # Bottom x-labels
            draw.rectangle([x - 20, height - 25, x + 20, height - 11], fill=bg_box_color)
            draw.text((x - 10, height - 24), f"{x}", fill=text_color, font=font)

        # Draw horizontal lines & tick labels
        for y in range(0, height, step):
            draw.line([(0, y), (width, y)], fill=line_color, width=1)
            # Left y-labels
            draw.rectangle([10, y - 8, 40, y + 6], fill=bg_box_color)
            draw.text((15, y - 6), f"{y}", fill=text_color, font=font)
            # Right y-labels
            draw.rectangle([width - 45, y - 8, width - 15, y + 6], fill=bg_box_color)
            draw.text((width - 40, y - 6), f"{y}", fill=text_color, font=font)

        # Draw small coordinate dots & label boxes at intersections
        for x in range(step, width, step * 2):
            for y in range(step, height, step * 2):
                draw.ellipse([x - 3, y - 3, x + 3, y + 3], fill=(236, 72, 153, 255))
                label = f"{x},{y}"
                draw.rectangle([x - 30, y + 5, x + 30, y + 17], fill=bg_box_color)
                draw.text((x - 25, y + 6), label, fill=text_color, font=font)

        return grid_img
        
    def _is_screen_changed(self, img: Image.Image) -> bool:
        """Compare current screenshot with the previous screenshot to detect significant changes."""
        if self._prev_image is None:
            self._prev_image = img
            return True
            
        try:
            # Resize to 32x32 grayscale to reduce noise and check faster
            img_small = img.resize((32, 32)).convert("L")
            prev_small = self._prev_image.resize((32, 32)).convert("L")
            
            diff = ImageChops.difference(img_small, prev_small)
            stat = ImageStat.Stat(diff)
            mean_diff = stat.mean[0]  # Mean pixel difference (0-255)
            
            # Update previous image reference
            self._prev_image = img
            
            # Threshold of 2.0 ignores minor noise/clock changes but catches windows/scrolling
            if mean_diff < 2.0:
                logger.info(f"[Vision] Screen unchanged (mean diff: {mean_diff:.3f}). Skipping scan.")
                return False
                
            logger.info(f"[Vision] Screen changed (mean diff: {mean_diff:.3f}). Proceeding with scan.")
            return True
        except (ValueError, TypeError, AttributeError) as e:
            logger.warning(f"Error checking screen difference: {e}. Defaulting to True.")
            self._prev_image = img
            return True

    async def scan_screen(self, force: bool = False) -> Tuple[Union[str, None], Optional[Image.Image]]:
        """Capture screen via DXCAM/GPU and query vision provider with coordinates overlay."""
        try:
            loop = asyncio.get_event_loop()
            
            # Execute direct GPU frame grab in executor
            img = await loop.run_in_executor(None, self._capture_sync)
            if img == "offline":
                return "Screen unavailable", None
            if img is None:
                raise Exception("Unable to capture screen.")

            # Offload CPU-heavy pixel-level change detection to worker thread to prevent event-loop stutter
            if not force:
                is_changed = await asyncio.to_thread(self._is_screen_changed, img)
                if not is_changed:
                    if self._cached_description:
                        logger.info("[Vision] Screen unchanged. Returning VLM cache HIT.")
                        return self._cached_description, img
                    logger.info("[Vision] Screen unchanged. No cached description available.")
                    return "Screen unchanged", None
            
            logger.info("[Vision] Screen changed. VLM cache MISS. Querying VLM provider.")
            # Disk I/O & PNG compression are offloaded to avoid 50-150ms event-loop freezes
            os.makedirs("data", exist_ok=True)
            await asyncio.to_thread(img.save, "data/last_scan.png")
            
            # Draw interactive coordinate grid overlay asynchronously if configured
            if config.get("VISION_GRID_OVERLAY", True):
                img_with_grid = await asyncio.to_thread(self.draw_coordinate_grid, img)
                await asyncio.to_thread(img_with_grid.save, "data/last_scan_grid.png")
                # Send grid-drawn image to VLM provider
                description = await self._analyze(img_with_grid)
            else:
                description = await self._analyze(img)
                
            self._cached_description = description
            return description, img

            
        except Exception as scan_err:
            logger.error(f"Scan Error: {scan_err}")
            # Graceful fallback: attempt standard PIL ImageGrab if DXCAM/GPU grab fails
            try:
                from PIL import ImageGrab
                img = await loop.run_in_executor(None, ImageGrab.grab)
                if img:
                    # Check fallback image change detection in thread pool as well
                    if not force:
                        is_changed = await asyncio.to_thread(self._is_screen_changed, img)
                        if not is_changed:
                            if self._cached_description:
                                return self._cached_description, img
                            return "Screen unchanged", None
                    await asyncio.to_thread(img.save, "data/last_scan.png")
                    description = await self._analyze(img)
                    self._cached_description = description
                    return description, img
            except Exception as grab_err:
                logger.error(f"ImageGrab fallback failed: {grab_err}")
            # Retain scan_err explicitly to avoid Python 3 except-scope unbinding (UnboundLocalError)
            return f"My visual sensors are a bit blurry, Master... {scan_err}", None




    async def analyze_file(self, file_path: str) -> str:
        """Analyze a local image file (Cloud First, Ollama Fallback)."""
        try:
            loop = asyncio.get_event_loop()
            # Open image in thread
            img = await loop.run_in_executor(None, Image.open, file_path)
            # Analyze
            description = await self._analyze(img)
            return description
        except (OSError, ValueError) as e:
            return f"Error analyzing file: {e}"

    async def analyze_base64(self, b64_str: str) -> str:
        """Analyze a base64 encoded image (routed through the configured provider)."""
        import base64
        try:
            image_data = base64.b64decode(b64_str)
            img = Image.open(io.BytesIO(image_data)).convert("RGB")
            return await self._analyze(img)
        except (OSError, ValueError) as e:
            logger.error(f"Base64 Analysis Error: {e}")
            return "I tried to look, but the image data is corrupted, Master."

    async def _analyze(self, image: Image.Image) -> str:
        """Send image to the configured vision provider."""
        provider = config.get("VISION_PROVIDER", "transformers").lower()
        logger.info(f"[Vision] Routing image analysis. Provider: {provider}")
        if provider in ("ollama", "openai"):
            return await self._analyze_ollama(image)
        else:
            return await self._analyze_transformers(image)

    async def _analyze_transformers(self, image: Image.Image) -> str:
        """High-performance on-device vision using AutoModelForImageTextToText."""
        import torch
        from transformers import AutoProcessor, AutoModelForImageTextToText
        
        model_name = config.get("VISION_MODEL", "openbmb/MiniCPM-V-4.6")
        if "/" not in model_name:
            # Fallback wrapper if just passed "minicpm-v-4.6"
            model_name = "openbmb/MiniCPM-V-4.6"

        # Lazy loading to preserve boot RAM/VRAM
        if not hasattr(self, "_hf_model") or self._hf_model is None:
            logger.info(f"[Vision] Lazy-loading {model_name} onto device...")
            
            # Auto detect best precision & device
            if torch.cuda.is_available():
                device_args = {"torch_dtype": torch.float16, "device_map": "auto"}
                logger.info("[Vision] CUDA detected! Loading with Float16 acceleration.")
            elif hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
                device_args = {"torch_dtype": torch.float16, "device_map": "auto"}
                logger.info("[Vision] MPS (Apple Silicon) detected! Loading with Float16 acceleration.")
            else:
                device_args = {"torch_dtype": torch.float32}
                logger.info("[Vision] CPU Only mode. Loading with Float32 precision.")
                try:
                    torch.set_num_threads(2)
                    logger.info("[Vision] Set torch.set_num_threads(2) to prevent CPU starvation.")
                except (AttributeError, RuntimeError) as thread_err:
                    logger.warning(f"[Vision] Could not set torch CPU threads: {thread_err}")
                
            def _load_model():
                try:
                    # Try offline loading first to avoid slow remote HTTP calls to Hugging Face
                    processor = AutoProcessor.from_pretrained(model_name, trust_remote_code=True, local_files_only=True)
                    model = AutoModelForImageTextToText.from_pretrained(
                        model_name, 
                        trust_remote_code=True,
                        local_files_only=True,
                        **device_args
                    )
                except (OSError, ValueError) as e:
                    logger.info(f"[Vision] Offline loading failed ({e}). Fetching from Hugging Face...")
                    processor = AutoProcessor.from_pretrained(model_name, trust_remote_code=True)
                    model = AutoModelForImageTextToText.from_pretrained(
                        model_name, 
                        trust_remote_code=True,
                        **device_args
                    )
                model.eval()
                return processor, model

            loop = asyncio.get_event_loop()
            self._hf_processor, self._hf_model = await loop.run_in_executor(None, _load_model)

        loop = asyncio.get_event_loop()
        def _generate():
            # Apply CPU thread limit inside executor thread if CPU mode
            if not torch.cuda.is_available() and not (hasattr(torch.backends, "mps") and torch.backends.mps.is_available()):
                try:
                    torch.set_num_threads(2)
                except RuntimeError:
                    pass
            with torch.no_grad():
                # Format using MiniCPM-V chat template
                messages = [
                    {
                        "role": "user",
                        "content": [
                            {"type": "image", "image": image},
                            {"type": "text", "text": "Describe this image in detail. What objects, text, or actions are visible?"}
                        ]
                    }
                ]
                
                inputs = self._hf_processor.apply_chat_template(
                    messages,
                    add_generation_prompt=True,
                    tokenize=True,
                    return_dict=True,
                    return_tensors="pt"
                )
                
                # Move to same device as model
                device = next(self._hf_model.parameters()).device
                for k, v in inputs.items():
                    if isinstance(v, torch.Tensor):
                        inputs[k] = v.to(device)

                outputs = self._hf_model.generate(
                    **inputs,
                    max_new_tokens=250,
                    repetition_penalty=1.1,
                    temperature=0.7,
                    do_sample=True
                )
                
                # Decode and slice out prompt tokens
                input_len = inputs["input_ids"].shape[-1]
                response = self._hf_processor.decode(outputs[0][input_len:], skip_special_tokens=True)
                return response.strip()

        return await loop.run_in_executor(None, _generate)


    async def _analyze_ollama(self, image: Image.Image) -> str:
        """Native local vision using Ollama or LM Studio with optimized resolution and context."""
        import requests
        import base64
        
        # Optimize image for rapid VLM inference (max 768px, 80% JPEG)
        img_copy = image.copy().convert("RGB")
        img_copy.thumbnail((768, 768))
        buffered = io.BytesIO()
        img_copy.save(buffered, format="JPEG", quality=80)
        img_str = base64.b64encode(buffered.getvalue()).decode("utf-8")
        
        vision_provider = config.get("VISION_PROVIDER", "ollama").lower()
        model = config.get("VISION_MODEL") or "moondream:latest"
        
        # If user assigned a text-only LLM model as vision model, fallback to VLM
        text_only_models = ("gemma", "llama3:", "qwen2", "mistral", "deepseek")
        if any(tm in model.lower() for tm in text_only_models) and "vision" not in model.lower() and "llava" not in model.lower() and "moondream" not in model.lower() and "minicpm" not in model.lower():
            logger.info(f"[Vision] '{model}' is a text-only LLM. Auto-switching vision engine to VLM 'moondream:latest'.")
            model = "moondream:latest"
        
        try:
            loop = asyncio.get_event_loop()
            
            if vision_provider == "openai" or config.get("PROVIDER") == "OpenAI":
                # LM Studio Style (OpenAI compatible with Image Support)
                llm_url = config.get("LLM_URL", "http://127.0.0.1:1234/v1/chat/completions")
                if "11434" in llm_url:
                    url = "http://127.0.0.1:1234/v1/chat/completions"
                else:
                    url = llm_url
                    if not url.endswith("/chat/completions"):
                        url = url.rstrip("/") + "/chat/completions"
                        
                payload = {
                    "model": model,
                    "messages": [
                        {
                            "role": "user",
                            "content": [
                                {"type": "text", "text": getattr(self, "scene_prompt", None) or "Describe what windows, apps, code, or content are visible on this computer screen in 1-2 sentences."},
                                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{img_str}"}}
                            ]
                        }
                    ],
                    "stream": False
                }
                from core.utils import verify_connection_safety
                verify_connection_safety(url)
                def _req():
                    _key = config.get("GEMINI_API_KEY") or config.get("API_KEY") or ""
                    _headers = {"Authorization": f"Bearer {_key}"} if _key and "generativelanguage.googleapis.com" in url else {}
                    resp = requests.post(url, json=payload, headers=_headers, timeout=30)
                    resp.raise_for_status()
                    return resp.json()["choices"][0]["message"]["content"]
            else:
                # Ollama Style
                llm_url = config.get("LLM_URL", "http://127.0.0.1:11434/api/chat")
                # Deduce base URL
                if "11434" in llm_url:
                    base_url = "http://127.0.0.1:11434"
                else:
                    base_url = "http://127.0.0.1:11434"
                
                url = f"{base_url}/api/generate"
                payload = {
                    "model": model,
                    "prompt": "Describe what windows, apps, code, or content are visible on this computer screen in 1-2 sentences.",
                    "images": [img_str],
                    "stream": False,
                    "options": {
                        "num_ctx": 2048,
                        "num_predict": 100,
                        "temperature": 0.2
                    }
                }
                from core.utils import verify_connection_safety
                verify_connection_safety(url)
                def _req():
                    try:
                        resp = requests.post(url, json=payload, timeout=90)
                        if resp.status_code != 200:
                            logger.warning(f"[Vision] VLM provider returned status {resp.status_code}: {resp.text[:150]}")
                            return "Visual scan temporarily unavailable (VLM model loading or busy)."
                        data = resp.json()
                        return data.get("response", "").strip() or "No visual details captured."
                    except (requests.exceptions.RequestException, KeyError, ValueError) as err:
                        logger.warning(f"[Vision] VLM query failed: {err}")
                        return "Visual scan temporarily unavailable."
            
            return await loop.run_in_executor(None, _req)
        except Exception as e:
            logger.error(f"[Vision] Local Vision Error ({vision_provider}): {e}")
            return "Visual sensors adjusting, Master."

    async def capture_camera(self) -> Image.Image:
        """Capture a frame from the default camera."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._capture_camera_sync)

    def _capture_camera_sync(self) -> Image.Image:
        import cv2
        import time

        if self._video_cap is None:
            self._video_cap = cv2.VideoCapture(0)

        if not self._video_cap.isOpened():
            self._video_cap.open(0)

        if not self._video_cap.isOpened():
            raise Exception("Could not open camera sensors, Master...")

        # Flush the buffer by reading several frames to obtain the newest frame
        frame = None
        for _ in range(5):
            ret, frame = self._video_cap.read()
            if not ret or frame is None:
                time.sleep(0.01)

        if frame is None:
            raise Exception("Failed to grab a clear frame...")

        # Convert BGR to RGB
        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        return Image.fromarray(frame_rgb)

