import json
import threading
import time
import requests
import os
import re
import queue
import random
import uuid
import websocket # pip install websocket-client
import ctypes 
import pyperclip 
import subprocess
from datetime import datetime, timedelta, timezone
from playwright.sync_api import sync_playwright

# 导入配置文件
import config
city="溧阳" #你所在的城市（中文）
# ================= 👁️ 桌面感知模块 =================

class SenseManager:
    def __init__(self, msg_queue, senpai_id, bot_client): 
        self.msg_queue = msg_queue 
        self.senpai_id = senpai_id 
        self.bot_client = bot_client
        self.last_log_window = "" 
        self.last_triggered_window = "" 
        self.pending_window = "" 
        self.stability_counter = 0 
        self.last_clipboard = ""
        self.running = True
        
        self.IGNORED_APPS = [
            "Sasa Chat", "Sasa", "Gemini", "sasa_qq_bot",
            "Command Prompt", "cmd.exe", "Windows PowerShell", "Anaconda Prompt",
            "Task Manager", "任务管理器", "Select file", "打开", "另存为", 
            "Program Manager", "NVIDIA Overlay", "Settings", "Microsoft Text Input Application",
            "python", "py.exe",
            "要恢复页面吗？", "Restore pages?", "Google Chrome"
        ]

    def start_monitoring(self):
        threading.Thread(target=self._monitor_loop, daemon=True).start()

    def _get_active_window_title(self):
        try:
            hwnd = ctypes.windll.user32.GetForegroundWindow()
            length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
            buff = ctypes.create_unicode_buffer(length + 1)
            ctypes.windll.user32.GetWindowTextW(hwnd, buff, length + 1)
            return buff.value
        except:
            return ""

    def _monitor_loop(self):
        print("[Sense] 桌面感知模块已启动 (智能识别版)")
        while self.running:
            try:
                self._check_active_window()
                self._check_clipboard()
            except Exception as e:
                pass
            time.sleep(1.0) 

    def _check_active_window(self):
        if not self.running: return
        raw_title = self._get_active_window_title().strip()
        if not raw_title: return

        if raw_title != self.last_log_window:
            self.last_log_window = raw_title

        is_ignored = False
        for keyword in self.IGNORED_APPS:
            if keyword.lower() in raw_title.lower():
                is_ignored = True
                break
        
        if is_ignored:
            self.stability_counter = 0
            self.pending_window = ""
            return

        if raw_title == self.pending_window:
            self.stability_counter += 1
        else:
            self.pending_window = raw_title
            self.stability_counter = 0
        
        if self.stability_counter == 300 and raw_title != self.last_triggered_window: # 5分钟
            self.last_triggered_window = raw_title
            print(f"👁️ [Sense] 发现前辈已专注 5 分钟: {raw_title}")
            
            gmt8_time = datetime.now(timezone(timedelta(hours=8))).strftime('%H:%M')
            event_prompt = (
                f"(System Event [Time {gmt8_time} GMT+8]: The user has been focused on a window titled '{raw_title}' for 5 minutes. "
                "Please analyze what they are doing and generate a character response. "
                "Output STRICTLY in the standard [Emotion] / DISPLAY / AUDIO format.)"
            )
            
            print(f"🚀 [Sense] 感知消息绕过缓冲，直接发送...")
            self.bot_client.last_event_timestamp = time.time()
            self.bot_client.idle_prompt_sent = False
            self.bot_client.current_idle_threshold = random.randint(1800, 3600)
            
            self.msg_queue.put(("private", int(self.senpai_id), {"user_id": int(self.senpai_id)}, event_prompt, None))

    def _check_clipboard(self):
        if not self.running: return
        try:
            content = pyperclip.paste().strip()
            if not content or content == self.last_clipboard:
                return

            if len(content) > 1000:
                print(f"📋 [Sense] 剪贴板内容过长 ({len(content)} > 1000)，已忽略。")
                self.last_clipboard = content 
                return

            self.last_clipboard = content
            event_prompt = None

            # 1. 检查日文
            if re.search(r'[\u3040-\u309F\u30A0-\u30FF]', content) and len(content) < 100:
                print(f"📋 [Sense] 日文剪贴板: {content[:10]}...")
                event_prompt = f"(System Event: User copied this text: '{content}'. It seems to be Japanese. Please translate or explain it briefly for him.)"

            # 2. 检查程序错误
            else:
                error_keywords = [
                    "segmentation fault", "traceback", "exception", 
                    "error:", "fatal error", "failed", "unhandled exception"
                ]
                content_lower = content.lower()
                for keyword in error_keywords:
                    if keyword in content_lower:
                        print(f"📋 [Sense] 程序错误: {content[:15]}...")
                        error_snippet = content[max(0, content_lower.find(keyword)-20) : content_lower.find(keyword)+len(keyword)+30]
                        event_prompt = f"(System Event: User copied a programming error: '...{error_snippet}...'. React with concern and support, like 'Senpai, are you okay? That looks like a tough bug!')"
                        break
            
            # 3. 如果触发了任一事件，发送
            if event_prompt:
                print(f"🚀 [Sense] 感知消息绕过缓冲，直接发送...")
                self.bot_client.last_event_timestamp = time.time()
                self.bot_client.idle_prompt_sent = False
                self.bot_client.current_idle_threshold = random.randint(1800, 3600)
                
                self.msg_queue.put(("private", int(self.senpai_id), {"user_id": int(self.senpai_id)}, event_prompt, None))

        except Exception as e:
            pass

# ================= 🧠 后端逻辑 (Gemini + TTS + 角色解析) =================

class SasaBrain:
    def __init__(self):
        self.playwright = None
        self.browser = None
        self.page = None
        self.is_ready = False
        self.is_first_chat_message = True 
        self.last_sent_payload = {} 
        self.current_gpt_weight = "" 

    def log(self, text):
        print(f"[{datetime.now().strftime('%H:%M:%S')}] [Brain] {text}")

    def init_models(self):
        try:
            self.log(f"Loading default models...")
            requests.get(f"{config.GPT_SOVITS_URL}/set_gpt_weights", params={"weights_path": config.DEFAULT_GPT_MODEL_PATH})
            requests.get(f"{config.GPT_SOVITS_URL}/set_sovits_weights", params={"weights_path": config.SOVITS_MODEL_PATH})
            self.current_gpt_weight = config.DEFAULT_GPT_MODEL_PATH
            return True
        except Exception as e:
            self.log(f"Init models error: {e}")
            return False

    def switch_gpt_weights(self, emotion_key):
        """根据情感切换 GPT 模型"""
        if not emotion_key: return

        target_filename = f"sasa-{emotion_key}-e15.ckpt"
        target_path = os.path.join(config.GPT_WEIGHTS_DIR, target_filename)

        if not os.path.exists(target_path):
            # self.log(f"⚠️ 找不到情感模型 {target_filename}，保持当前模型或回退默认。")
            target_path = config.DEFAULT_GPT_MODEL_PATH

        if self.current_gpt_weight == target_path:
            return

        try:
            self.log(f"🔄 切换 GPT 模型: {os.path.basename(target_path)}")
            res = requests.get(f"{config.GPT_SOVITS_URL}/set_gpt_weights", params={"weights_path": target_path})
            if res.status_code == 200:
                self.current_gpt_weight = target_path
            else:
                self.log(f"❌ 模型切换失败: {res.text}")
        except Exception as e:
            self.log(f"❌ 模型切换异常: {e}")

    def start_browser(self):
        try:
            self.log(f"Loading user data from: {config.USER_DATA_DIR}")
            self.playwright = sync_playwright().start()
            self.browser = self.playwright.chromium.launch_persistent_context(
                user_data_dir=config.USER_DATA_DIR, 
                channel="chrome", 
                headless=False, 
                args=["--disable-gpu", "--no-first-run", "--disable-blink-features=AutomationControlled"]
            )
            
            self.page = self.browser.new_page()
            
            if len(self.browser.pages) > 1 and "about:blank" in self.browser.pages[0].url:
                self.browser.pages[0].close()
                
            self.page.goto(config.GEMINI_URL)
            self.page.wait_for_timeout(3000)
            self.is_ready = True
            return True
        except Exception as e:
            self.log(f"Browser Error: {e}")
            return False

    def send_message(self, text, image_path, chat_log_path, memory_summary, is_raw_task=False):
        if not self.is_ready: return None
        try:
            # 1. 状态检查
            stop_btn_selector = "button[aria-label*='Stop'], button[aria-label*='停止']"
            for _ in range(30):
                if self.page.locator(stop_btn_selector).count() > 0 and self.page.locator(stop_btn_selector).is_visible():
                    self.log("⏳ 等待上一轮生成结束...")
                    time.sleep(0.5)
                else:
                    break
            
            # 2. 注入系统指令
            if is_raw_task:
                # 用于总结任务
                full_text = (
                    f"{text}\n\n"
                    f"[end of output]" 
                )
            else:
                # 用于聊天任务
                current_time = datetime.now(timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M:%S')
                system_instruction = config.SYSTEM_PROMPT_TEMPLATE.format(
                    allowed_emotions=config.ALLOWED_EMOTIONS,
                    memory_summary=memory_summary,
                    current_time=current_time,
                    user_text=text
                )
                full_text = system_instruction

            self.log(f"📤 发送: {text[:30]}... (RAG: {os.path.exists(chat_log_path) if chat_log_path else False})")
            
            # 3. RAG 文件上传
            add_btn = self.page.locator("mat-icon[data-mat-icon-name='add_2']").first
            
            should_upload_history = False
            
            if is_raw_task:
                # 总结任务总是尝试上传
                if chat_log_path and os.path.exists(chat_log_path):
                    should_upload_history = True
            
            elif text == config.IDLE_DEBUG_PROMPT:
                # 调试任务总是尝试上传
                if chat_log_path and os.path.exists(chat_log_path):
                    should_upload_history = True
                    self.log("✅ [RAG] 调试指令触发，将上传聊天记录。")
                
            elif self.is_first_chat_message:
                # 如果是会话的第一次聊天
                self.is_first_chat_message = False 
                if chat_log_path and os.path.exists(chat_log_path):
                    should_upload_history = True 
                    self.log("✅ [RAG] 会话首次消息，检测到聊天记录，将执行上传。")
                else:
                    self.log("ℹ️ [RAG] 会话首次消息，未检测到聊天记录，本会话将不上传。")
            
            # a. 上传聊天记录
            if should_upload_history:
                try:
                    if add_btn.is_visible():
                        add_btn.click()
                        time.sleep(0.5)
                        upload_btn = self.page.locator("button[data-test-id='local-images-files-uploader-button']").first
                        if upload_btn.is_visible():
                            with self.page.expect_file_chooser() as fc_info:
                                upload_btn.click()
                            file_chooser = fc_info.value
                            file_chooser.set_files(chat_log_path)
                            
                            if is_raw_task:
                                self.log("✅ 聊天记录已上传 (用于总结)")
                            elif text == config.IDLE_DEBUG_PROMPT:
                                self.log("✅ 聊天记录已上传 (用于调试)")
                            else:
                                self.log("✅ 聊天记录已上传 (本会话首次)")
                                
                            time.sleep(3.0) 
                except Exception as e:
                    self.log(f"⚠️ 聊天记录上传失败: {e}")

            # b. 上传图片
            if image_path:
                try:
                    if add_btn.is_visible():
                        add_btn.click()
                        time.sleep(0.5)
                        upload_btn = self.page.locator("button[data-test-id='local-images-files-uploader-button']").first
                        if upload_btn.is_visible():
                            with self.page.expect_file_chooser() as fc_info:
                                upload_btn.click()
                            file_chooser = fc_info.value
                            file_chooser.set_files(image_path)
                            self.log("✅ 图片已上传")
                            time.sleep(3.0) 
                except Exception as e:
                    self.log(f"⚠️ 图片上传警告: {e}")

            # 4. 发送最终的 Prompt
            responses = self.page.locator("model-response")
            if responses.count() == 0: responses = self.page.locator(".model-response-text")
            prev_count = responses.count()

            input_box = None
            possible_selectors = [
                "div[role='textbox']", 
                "rich-textarea div[contenteditable='true']", 
                "div[contenteditable='true']", 
                "textarea"
            ]
            
            for selector in possible_selectors:
                el = self.page.locator(selector).first
                if el.is_visible():
                    input_box = el
                    break
            
            if not input_box:
                self.log("❌ 找不到输入框")
                return None

            input_box.click()
            input_box.fill(full_text)
            time.sleep(1.0)
            
            send_btn = self.page.locator("button[aria-label*='Send'], button[aria-label*='发送']").first
            if send_btn.is_visible():
                send_btn.click()
            else:
                input_box.press("Enter")
            
            time.sleep(1.0)
            try:
                current_val = input_box.inner_text()
                if len(current_val.strip()) > 0:
                    self.log("⚠️ 消息卡在输入框，尝试重试发送...")
                    send_btn = self.page.locator("button[aria-label*='Send'], button[aria-label*='发送']").first
                    if send_btn.is_visible():
                        send_btn.click()
                    else:
                        input_box.press("Enter")
            except: pass

            self.last_sent_payload = {
                "text": text,
                "image_path": image_path,
                "chat_log_path": chat_log_path,
                "memory_summary": memory_summary,
                "is_raw_task": is_raw_task
            }
            return prev_count
            
        except Exception as e:
            self.log(f"❌ 发送消息错误: {e}")
            return None

    def get_reply(self, prev_count):
            self.log("⏳ [GetReply] 等待 Gemini 响应气泡出现...")
            
            INVALID_PHRASES = ["自定义 Gem", "Custom Gem", "Thinking", "思考中"]
            STOP_BTN_SELECTOR = "button[aria-label*='Stop'], button[aria-label*='停止']"
            
            start_time = time.time()
            target_element = None
            
            # ================= 阶段 1: 等待新的回复框出现 (最多 30秒) =================
            while time.time() - start_time < 30:
                responses = self.page.locator("model-response")
                if responses.count() == 0: 
                    responses = self.page.locator(".model-response-text") 
                
                current_count = responses.count()
                
                if current_count > prev_count:
                    target_element = responses.nth(current_count - 1)
                    self.log(f"✅ [GetReply] 捕获到新回复框 (Index: {current_count - 1})")
                    break
                
                time.sleep(0.5)
                
            if not target_element:
                self.log("❌ [GetReply] 超时：未检测到新回复框生成。")
                return "GET_REPLY_TIMEOUT"

            # ================= 阶段 2: 监听流式输出 (最长 2 分钟) =================
            self.log("⏳ [GetReply] 开始监听流式输出...")
            
            last_text = ""
            stable_counter = 0 
            check_interval = 0.5 
            max_duration = 120 
            
            stream_start_time = time.time()
            
            while time.time() - stream_start_time < max_duration:
                try:
                    current_text = target_element.inner_text().strip()
                except Exception as e:
                    self.log(f"⚠️ [GetReply] 元素读取错误: {e}")
                    time.sleep(1)
                    continue

                if "[end of output]" in current_text.lower():
                    self.log(f"✅ [GetReply] 检测到 [end of output] 标记，生成完成。")
                    self.log(f"📥 [Final Content] Length: {len(current_text)}")
                    return re.sub(r'\[end of output\]', '', current_text, flags=re.IGNORECASE).strip()

                is_generating_ui = False
                if self.page.locator(STOP_BTN_SELECTOR).count() > 0:
                    if self.page.locator(STOP_BTN_SELECTOR).is_visible():
                        is_generating_ui = True

                if current_text != last_text:
                    if len(current_text) - len(last_text) > 5:
                        print(f"\r[Brain] 🔄 Generating... (Len: {len(current_text)})", end="", flush=True)
                    
                    last_text = current_text
                    stable_counter = 0
                else:
                    if len(current_text) > 0:
                        stable_counter += 1
                
                if not is_generating_ui and stable_counter >= 4: 
                    is_valid = True
                    for phrase in INVALID_PHRASES:
                        if phrase in current_text and len(current_text) < 50: 
                            is_valid = False
                            break
                    
                    if is_valid and len(current_text) > 5:
                        print("") 
                        self.log(f"✅ [GetReply] 文本稳定且 UI 停止，生成完成。")
                        return current_text
                    else:
                        stable_counter = 0
                
                time.sleep(check_interval)

            self.log("❌ [GetReply] 2分钟流式读取超时！返回目前已截取的内容。")
            print("")
            return last_text

    def split_text(self, text):
        pattern = r'(?<=[。])' 
        segments = re.split(pattern, text)
        return [s.strip() for s in segments if s.strip()]

    def text_to_speech(self, text, emotion_key, output_filename="reply.wav"):
        if not text: return False
        
        # 切换权重
        self.switch_gpt_weights(emotion_key)

        config_item = config.EMOTION_MAP.get(emotion_key, config.EMOTION_MAP["neutral"])
        self.log(f"🎤 正在渲染 ({emotion_key}): {output_filename} | {text[:10]}...")
        
        payload = {
            "text": text, "text_lang": "ja",
            "ref_audio_path": config_item["ref_audio_path"],
            "prompt_text": config_item["prompt_text"],
            "prompt_lang": config_item["prompt_lang"],
            "aux_ref_audio_paths": [], 
            "text_split_method": "cut5", "batch_size": 1, "sample_steps": 32,
            "media_type": "wav", "streaming_mode": False,
            "top_k": 20, "top_p": 1.0, "temperature": 1.0, "speed_factor": 1.0, "repetition_penalty": 1.35
        }
        try:
            res = requests.post(f"{config.GPT_SOVITS_URL}/tts", json=payload)
            if res.status_code == 200 and res.content[:4] == b'RIFF':
                with open(output_filename, "wb") as f: f.write(res.content)
                return True
        except: pass
        return False

    def get_random_image(self, emotion_key):
        img_list = config.IMAGE_MAP.get(emotion_key, config.IMAGE_MAP["neutral"])
        if not img_list: return None
        img_name = random.choice(img_list)
        base_name = os.path.splitext(img_name)[0]
        possible_exts = [".png", ".jpg", ".jpeg", ".webp"]
        orig_ext = os.path.splitext(img_name)[1]
        if orig_ext: possible_exts.insert(0, orig_ext)
        for ext in possible_exts:
            path = os.path.join(config.IMAGE_ASSET_DIR, base_name + ext)
            if os.path.exists(path): return path
        return None

    def parse_and_play(self, raw_text):
            # ================= 1. 情感标签识别 =================
            # 动态获取 config 中定义的所有情感 key
            # 注意：config.EMOTION_MAP 的 key 必须是小写
            known_emotions = config.EMOTION_MAP.keys()
            
            detected_key = "neutral"
            found_tags = re.findall(r'\[([a-zA-Z0-9_]+)\]', raw_text)
            
            for tag in found_tags:
                tag_lower = tag.lower()
                # 简单匹配：如果 tag 存在于 key 中
                if tag_lower in known_emotions:
                    detected_key = tag_lower
                    self.log(f"🎭 情感识别成功: [{tag}] -> {detected_key}")
                    break
                
                # 兼容性映射 (可选，如果在 config 里没有定义这些别名，这里可以保留一部分硬编码映射或者在 config 里加)
                # 这里为了完全依赖 config，建议在 config.EMOTION_MAP 里把 'happy' 和 'energetic' 都指向同一个配置
                # 暂时保留部分硬编码映射以防万一
                map_alias = {
                    "love": "love_explosion", "confession": "love_explosion",
                    "shy": "shy_normal", "romantic": "shy_romantic",
                    "sad": "sad_normal", "wailing": "sad_loud"
                }
                if tag_lower in map_alias and map_alias[tag_lower] in known_emotions:
                    detected_key = map_alias[tag_lower]
                    break
                
            if detected_key == "neutral":
                self.log("⚠️ 未能匹配有效情感标签，使用默认 [Neutral]。")

            # ================= 2. 免打扰时间识别 & 剔除 =================
            no_debug_range = None
            debug_match = re.search(r'\[NoDebugTime\]\s*(\d{1,2}:\d{2})\s*-\s*(\d{1,2}:\d{2})', raw_text, re.IGNORECASE)
            
            if debug_match:
                no_debug_range = (debug_match.group(1), debug_match.group(2))
                self.log(f"🕒 [Parse] 识别到免打扰时段: {no_debug_range}")
                raw_text = re.sub(r'\[NoDebugTime\]\s*\d{1,2}:\d{2}\s*-\s*\d{1,2}:\d{2}', '', raw_text, flags=re.IGNORECASE)
                self.log("✂️ [Parse] 已从回复中移除免打扰标签。")

            # ================= 3. 内容解析 (切分法) =================
            display_text_full = ""
            audio_texts = []
            
            split_pattern = r'(?i)((?:\*\*)?(?:DISPLAY|AUDIO)(?:\*\*)?[:：])'
            segments = re.split(split_pattern, raw_text)
            
            for i in range(1, len(segments), 2):
                header = segments[i].upper() 
                content = segments[i+1].strip() if i + 1 < len(segments) else ""
                content = re.sub(r'\[end of output\]', '', content, flags=re.IGNORECASE).strip()
                
                if "DISPLAY" in header:
                    display_text_full += content + " "
                elif "AUDIO" in header:
                    quotes = re.findall(r'(?:「(.*?)」|『(.*?)』)', content)
                    for q_speech, q_thought in quotes:
                        if q_speech: audio_texts.append(q_speech)
                        if q_thought: audio_texts.append(q_thought)

            display_text_full = display_text_full.strip()

            # ================= 4. 心理活动分离 =================
            display_text_thought = ""
            thought_matches = re.findall(r'[（(](.*?)[）)]', display_text_full)
            if thought_matches:
                display_text_thought = " ".join(thought_matches)
                
            display_text_speech = re.sub(r'[（(].*?[）)]', '', display_text_full).strip()
            
            speech_match = re.search(r'(?:紗々[:：]|纱纱[:：])?\s*「(.*?)」', display_text_speech)
            if speech_match and speech_match.group(1):
                display_text_speech = speech_match.group(1).strip()
            
            if not display_text_speech and not display_text_thought:
                display_text_speech = display_text_full

            self.log(f"🔍 [Parse Result] Emotion: {detected_key}")
            return display_text_speech, display_text_thought, audio_texts, detected_key, no_debug_range

# ================= 🧱 消息缓冲管理器 =================

class MessageBuffer:
    def __init__(self, callback):
        self.buffers = {} 
        self.callback = callback 
        self.lock = threading.Lock()
        self.WAIT_TIME = 30.0 

    def _get_buffer(self, session_id):
        if session_id not in self.buffers:
            self.buffers[session_id] = {'texts': [], 'image': None, 'timer': None}
        return self.buffers[session_id]

    def _flush(self, session_id):
        with self.lock:
            buf = self.buffers.get(session_id)
            if not buf: return
            if buf['timer']: buf['timer'].cancel()
            
            final_text = "\n".join(buf['texts']).strip()
            image = buf['image']
            
            buf['texts'] = []
            buf['image'] = None
            buf['timer'] = None
            
            if final_text or image:
                threading.Thread(target=self.callback, args=(session_id, final_text if final_text else None, image)).start()

    def add_text(self, session_id, text):
        with self.lock:
            buf = self._get_buffer(session_id)
            if buf['image']:
                print(f"⚡ [Buffer] {session_id}: 收到文字，与现有图片合并发送")
                buf['texts'].append(text) 
                self._flush(session_id) 
                return

            is_first_text = not buf['texts']
            buf['texts'].append(text)
            
            if is_first_text:
                print(f"⏳ [Buffer] {session_id}: 收到文字，等待图片 ({self.WAIT_TIME}s)...")
            else:
                print(f"➕ [Buffer] {session_id}: 收到新文字，已合并，重置等待时间...")

            if buf['timer']:
                buf['timer'].cancel()
            
            buf['timer'] = threading.Timer(self.WAIT_TIME, self._flush, args=[session_id])
            buf['timer'].start()

    def add_image(self, session_id, image_path):
        with self.lock:
            buf = self._get_buffer(session_id)
            if buf['texts']:
                print(f"⚡ [Buffer] {session_id}: 收到图片，与现有文字合并发送")
                buf['image'] = image_path
                self._flush(session_id)
                return

            if buf['image']:
                print(f"⚡ [Buffer] {session_id}: 收到新图片，发送旧缓存(仅图片)")
                self._flush(session_id) 
                buf = self._get_buffer(session_id)

            print(f"⏳ [Buffer] {session_id}: 收到图片，等待文字 ({self.WAIT_TIME}s)...")
            buf['image'] = image_path
            buf['timer'] = threading.Timer(self.WAIT_TIME, self._flush, args=[session_id])
            buf['timer'].start()

# ================= 🤖 OneBot V11 客户端 =================

def load_weather_log():
    default_log = {"last_weather_check_date": "", "no_debug_start": "00:00", "no_debug_end": "00:00"}
    if not os.path.exists(config.WEATHER_LOG_FILE):
        return default_log
    try:
        with open(config.WEATHER_LOG_FILE, 'r') as f:
            data = json.load(f)
            if "no_debug_start" not in data:
                data["no_debug_start"] = "00:00"
            if "no_debug_end" not in data:
                data["no_debug_end"] = "00:00"
            return data
    except:
        return default_log

def save_weather_log(log_data):
    try:
        with open(config.WEATHER_LOG_FILE, 'w') as f:
            json.dump(log_data, f, indent=2) 
    except Exception as e:
        print(f"[Weather] Log save error: {e}")

class ScheduleManager:
    def __init__(self, schedule_file):
        self.schedule_file = schedule_file
        self.schedule_data = []
        self.load_schedule()

    def load_schedule(self):
        try:
            with open(self.schedule_file, 'r', encoding='utf-8') as f:
                self.schedule_data = json.load(f)
            print(f"✅ [Schedule] 成功加载 {len(self.schedule_data)} 门课程")
        except Exception as e:
            print(f"❌ [Schedule] 加载失败: {e}")

    def get_current_week(self):
        start_date = datetime.strptime(config.SEMESTER_START_DATE, "%Y-%m-%d")
        now = datetime.now()
        delta = now - start_date
        return max(1, delta.days // 7 + 1)

    def parse_week_span(self, span_str):
        weeks = set()
        parts = span_str.split(',')
        for part in parts:
            if '-' in part:
                start, end = map(int, part.split('-'))
                for w in range(start, end + 1):
                    weeks.add(w)
            else:
                weeks.add(int(part))
        return weeks

    def get_time_range_from_span(self, time_span_str):
        try:
            if '-' in time_span_str:
                start_p, end_p = map(int, time_span_str.split('-'))
            else:
                start_p = int(time_span_str)
                end_p = start_p
            
            if start_p not in config.CLASS_PERIODS or end_p not in config.CLASS_PERIODS:
                return None, None
            
            (s_h, s_m), _ = config.CLASS_PERIODS[start_p]
            _, (e_h, e_m) = config.CLASS_PERIODS[end_p]
            
            now = datetime.now(timezone(timedelta(hours=8)))
            start_dt = now.replace(hour=s_h, minute=s_m, second=0, microsecond=0)
            end_dt = now.replace(hour=e_h, minute=e_m, second=0, microsecond=0)
            
            return start_dt, end_dt
        except Exception as e:
            print(f"⚠️ [Schedule] 时间段解析错误 ({time_span_str}): {e}")
            return None, None

    def get_current_class(self):
        now = datetime.now(timezone(timedelta(hours=8)))
        
        current_week = self.get_current_week()
        current_weekday_idx = now.weekday() 
        days_map = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        current_day_str = days_map[current_weekday_idx]

        for course in self.schedule_data:
            if course['Day'] != current_day_str:
                continue
            
            active_weeks = self.parse_week_span(course['WeekSpan'])
            if current_week not in active_weeks:
                continue
                
            start_dt, end_dt = self.get_time_range_from_span(course['TimeSpan'])
            if not start_dt:
                continue
                
            reminder_start = start_dt - timedelta(minutes=20)
            
            if reminder_start <= now <= end_dt:
                return course, start_dt, end_dt
                    
        return None, None, None

class OneBotClient:
    def __init__(self, brain):
        self.ws = None
        self.brain = brain 
        self.is_connected = False
        self.msg_queue = queue.Queue()
        self.echo_handlers = {} 
        self.sense_manager = None 
        self.is_shutting_down = False 
        
        self.log_data = load_weather_log()
        self.last_event_timestamp = time.time() 
        self.idle_prompt_sent = False 
        self.current_idle_threshold = random.randint(1800, 3600) 
        self.no_debug_start = self.log_data.get("no_debug_start", "00:00")
        self.no_debug_end = self.log_data.get("no_debug_end", "00:00")
        
        self.buffer_manager = MessageBuffer(self.on_buffer_flush)
        self.logging_lock = threading.Lock()
        self.scheduler = ScheduleManager(config.CLASS_SCHEDULE_FILE)
        self.last_class_reminder = None
        
        if not os.path.exists("temp_images"): os.makedirs("temp_images")

    def on_buffer_flush(self, session_id, text, image_path):
        print(f"🔥 [Process] 处理消息 Session: {session_id} | Text: {bool(text)} | Img: {bool(image_path)}")
        try:
            msg_type, target_id = session_id.split('_')
            target_id = int(target_id)
            data_mock = {'group_id': target_id} if msg_type == 'group' else {'user_id': target_id}
            self.msg_queue.put((msg_type, target_id, data_mock, text, image_path))
        except Exception as e:
            print(f"❌ Buffer callback error: {e}")

    def download_image(self, url):
        try:
            filename = f"temp_images/{uuid.uuid4()}.png"
            res = requests.get(url, stream=True)
            if res.status_code == 200:
                with open(filename, 'wb') as f:
                    for chunk in res.iter_content(1024):
                        f.write(chunk)
                return os.path.abspath(filename)
        except Exception as e:
            self.brain.log(f"❌ Image download error: {e}") 
        return None

    def on_message(self, ws, message):
        try:
            raw_data = json.loads(message)
            if isinstance(raw_data, list): data = raw_data[0]
            else: data = raw_data
        except Exception as e:
            print(f"❌ 解析消息失败: {e}")
            return
        
        if 'echo' in data:
            echo_id = data['echo']
            if echo_id in self.echo_handlers:
                self.echo_handlers[echo_id](data)
                del self.echo_handlers[echo_id]
            return

        if 'post_type' not in data or data['post_type'] == 'meta_event': return

        if data['post_type'] == 'message':
            msg_type = data.get('message_type') 
            user_id = data.get('user_id')
            self_id = data.get('self_id')
            
            if user_id == self_id: return
            
            if msg_type == 'group':
                session_id = f"group_{data['group_id']}"
            else:
                session_id = f"private_{user_id}"

            raw_message = data.get('raw_message', '')
            message_chain = data.get('message', [])
            
            text_content = ""
            image_url = None

            if isinstance(message_chain, list):
                for seg in message_chain:
                    if seg['type'] == 'text':
                        text_content += seg['data']['text']
                    elif seg['type'] == 'image':
                        image_url = seg['data']['url']
            else:
                text_content = raw_message

            print(f"📩 收到 [{session_id}]: TxtLen={len(text_content)}, HasImg={bool(image_url)}")

            if image_url:
                local_img_path = self.download_image(image_url)
                if local_img_path:
                    self.last_event_timestamp = time.time() 
                    self.idle_prompt_sent = False
                    self.current_idle_threshold = random.randint(1800, 3600)
                    self.buffer_manager.add_image(session_id, local_img_path)
            
            if text_content.strip():
                self.last_event_timestamp = time.time()
                self.idle_prompt_sent = False
                self.current_idle_threshold = random.randint(1800, 3600)
                self.buffer_manager.add_text(session_id, text_content.strip())

    
    def get_gmt8_time_str(self):
        tz = timezone(timedelta(hours=8))
        return datetime.now(tz).strftime('%Y-%m-%d %H:%M:%S')

    def check_class_schedule_trigger(self):
        course, start_dt, end_dt = self.scheduler.get_current_class()
        
        if course:
            course_key = f"{course['CourseName']}_{course['Day']}_{course['TimeSpan']}"
            
            start_str = start_dt.strftime("%H:%M")
            end_str = end_dt.strftime("%H:%M")
            
            if self.no_debug_start != start_str or self.no_debug_end != end_str:
                print(f"📚 [Schedule] 检测到上课: {course['CourseName']}，自动开启免打扰 ({start_str}-{end_str})")
                self.no_debug_start = start_str
                self.no_debug_end = end_str
                self.log_data["no_debug_start"] = start_str
                self.log_data["no_debug_end"] = end_str
                save_weather_log(self.log_data)

            if self.last_class_reminder != course_key:
                now = datetime.now(timezone(timedelta(hours=8)))
                if now < start_dt + timedelta(minutes=10):
                    now_str = now.strftime("%H:%M")
                    prompt = config.CLASS_REMINDER_PROMPT_TEMPLATE.format(
                        time=now_str,
                        course_name=course['CourseName'],
                        location=course['Location'],
                        time_span=course['TimeSpan']
                    )
                    
                    self.brain.log(f"📚 [Schedule] 发送上课提醒 Prompt...")
                    self.last_event_timestamp = time.time()
                    self.idle_prompt_sent = False
                    self.msg_queue.put(("private", int(config.SENPAI_QQ_ID), {"user_id": int(config.SENPAI_QQ_ID)}, prompt, None))
                    
                self.last_class_reminder = course_key
        else:
            pass 
    
    def processing_loop(self):
        print("🧠 启动主线程消息处理循环 (Playwright 安全模式)...")
        while True:
            try:
                task = self.msg_queue.get()
                
                if task == "SHUTDOWN_REQUEST":
                    self.brain.log("🛑 [MainThread] 收到关机指令，开始总结...")
                    self.trigger_summarization_and_shutdown()
                    self.brain.log("🛑 [MainThread] 总结完毕，退出处理循环。")
                    break 

                if task is None: 
                    self.brain.log("🛑 收到 None 任务，停止处理循环。")
                    break 
                
                msg_type, user_id, data, text, image_path = task
                self.handle_chat(msg_type, user_id, data, text, image_path)
                
            except KeyboardInterrupt:
                self.brain.log("🛑 [MainThread] 检测到 KeyboardInterrupt...")
                self.trigger_summarization_and_shutdown() 
                break
            except Exception as e:
                print(f"❌ 消息处理错误: {e}")

    def load_memory_summary(self, file_path):
        if not os.path.exists(file_path):
            return "（还没有摘要）"
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                return f.read()
        except Exception as e:
            self.brain.log(f"❌ [RAG] 摘要文件读取失败: {e}")
            return f"（摘要文件读取失败: {e}）"

    def log_chat_conversation(self, file_path, user_text, sasa_display, sasa_audio_list):
        with self.logging_lock:
            try:
                with open(file_path, 'a', encoding='utf-8') as f:
                    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                    
                    if user_text: 
                        f.write(f"[{timestamp}] User: {user_text}\n")
                    
                    if sasa_display:
                        f.write(f"[{timestamp}] Sasa (DISPLAY): {sasa_display}\n")
                        
                    for audio in sasa_audio_list:
                        f.write(f"[{timestamp}] Sasa (AUDIO): {audio}\n")
                        
                    f.write("\n") 
            except Exception as e:
                self.brain.log(f"❌ [RAG] 聊天记录写入失败: {e}")

    def handle_chat(self, msg_type, user_id, data, text, image_path):
        if self.is_shutting_down:
            self.brain.log("⚠️ 正在关机，已忽略新消息。")
            return

        final_text = text if text else "（一张图片）"
        
        memory_summary = self.load_memory_summary(config.MEMORY_SUMMARY_FILE)
        
        prev_count = self.brain.send_message(
            final_text, 
            image_path, 
            config.CHAT_LOG_FILE, 
            memory_summary, 
            is_raw_task=False 
        )
        if prev_count is None: return

        full_response = self.brain.get_reply(prev_count)
        
        retry_count = 0
        MAX_RETRIES = 3
        
        while full_response == "GET_REPLY_TIMEOUT" and retry_count < MAX_RETRIES:
            retry_count += 1
            self.brain.log(f"⏰ [Retry {retry_count}/{MAX_RETRIES}] Gemini 响应超时，正在刷新并重试...")
            
            try:
                self.brain.page.reload()
                self.brain.page.wait_for_timeout(5000) 
            except Exception as e:
                self.brain.log(f"❌ [Retry {retry_count}] 刷新页面失败: {e}")
                return 

            last_payload = self.brain.last_sent_payload
            if not last_payload:
                self.brain.log(f"❌ [Retry {retry_count}] 无法重试：未找到上次发送的数据。")
                return

            prev_count_retry = self.brain.send_message(
                last_payload["text"],
                last_payload["image_path"],
                last_payload["chat_log_path"],
                last_payload["memory_summary"],
                last_payload["is_raw_task"]
            )
            if prev_count_retry is None:
                self.brain.log(f"❌ [Retry {retry_count}] 重试发送失败。")
                return

            full_response = self.brain.get_reply(prev_count_retry)
        
        if full_response == "GET_REPLY_TIMEOUT":
            self.brain.log(f"❌ [Retry] 重试 {MAX_RETRIES} 次后仍然超时，放弃。")
            return
        
        display_speech, display_thought, audio_texts, emotion, no_debug_range = self.brain.parse_and_play(full_response)
        
        if no_debug_range:
            self.no_debug_start, self.no_debug_end = no_debug_range
            self.log_data["no_debug_start"] = self.no_debug_start
            self.log_data["no_debug_end"] = self.no_debug_end
            save_weather_log(self.log_data)
            self.brain.log(f"🕒 [Debug] 免打扰时段已更新为: {self.no_debug_start} - {self.no_debug_end} (已保存)")
            
        self.log_chat_conversation(config.CHAT_LOG_FILE, final_text, display_speech, audio_texts)
        
        target_id = data.get('group_id') if msg_type == 'group' else user_id

        def send_segment(segment_text, is_thought=False):
            if not segment_text: return
            
            wav_name = f"tts_{uuid.uuid4()}.wav"
            wav_path = os.path.abspath(os.path.join(os.getcwd(), wav_name))
            
            if self.brain.text_to_speech(segment_text, emotion, wav_path):
                cq_record = f"[CQ:record,file=file:///{wav_path}]"
                if msg_type == 'group': self.send_group_msg(target_id, cq_record)
                else: self.send_private_msg(target_id, cq_record)
                time.sleep(1.0)
            
            try: os.remove(wav_path) 
            except: pass

        if display_speech:
            self.brain.log(f"📝 Display (Speech): {display_speech}") 
            if msg_type == 'group': self.send_group_msg(target_id, display_speech)
            else: self.send_private_msg(target_id, display_speech)
            time.sleep(0.5)

        if display_thought:
            formatted_thought = f"（{display_thought}）"
            self.brain.log(f"📝 Display (Thought): {formatted_thought}") 

        if audio_texts:
            self.brain.log(f"🔊 Audio Segments: {len(audio_texts)}") 
            for seg in audio_texts:
                send_segment(seg)

        img_path = self.brain.get_random_image(emotion)
        if img_path:
            cq_img = f"[CQ:image,file=file:///{os.path.abspath(img_path)}]"
            if msg_type == 'group': self.send_group_msg(target_id, cq_img)
            else: self.send_private_msg(target_id, cq_img)

    def call_api(self, action, params, callback=None):
        echo_id = str(uuid.uuid4())
        if callback:
            self.echo_handlers[echo_id] = callback
        payload = {"action": action, "params": params, "echo": echo_id}
        if self.ws: self.ws.send(json.dumps(payload))

    def send_private_msg(self, user_id, text):
        self.call_api("send_private_msg", {"user_id": user_id, "message": text})

    def send_group_msg(self, group_id, text):
        self.call_api("send_group_msg", {"group_id": group_id, "message": text})

    def check_unread_on_startup(self):
            print("🔍 [Startup] 检查未读/最近消息 (严格参数模式)...")

            def handle_history_data(data, target_id, is_group):
                if not data or not data.get('data'):
                    return

                resp_data = data.get('data')
                msgs = []
                
                if isinstance(resp_data, dict) and 'messages' in resp_data:
                    msgs = resp_data['messages']
                elif isinstance(resp_data, list):
                    msgs = resp_data
                
                if not msgs: return

                last_msg = msgs[-1]
                msg_time = last_msg.get('time', 0)
                
                if time.time() - msg_time < 600:
                    sender_data = last_msg.get('sender', {})
                    sender_id = sender_data.get('user_id')
                    self_id = last_msg.get('self_id')
                    
                    if str(sender_id) != str(self_id):
                        print(f"🔔 [Startup] 发现 {'群' if is_group else '好友'} {target_id} 有新消息，准备回复...")
                        
                        raw_msg = last_msg.get('raw_message', '') or last_msg.get('message', '')
                        if isinstance(raw_msg, list): raw_msg = str(raw_msg)
                        
                        self.last_event_timestamp = time.time()
                        self.idle_prompt_sent = False
                        self.current_idle_threshold = random.randint(1800, 3600)
                        
                        session_id = f"group_{target_id}" if is_group else f"private_{target_id}"
                        self.buffer_manager.add_text(session_id, str(raw_msg))

            print(f"    -> 正在检查前辈 ({config.SENPAI_QQ_ID}) 的私聊记录...")
            
            params = {
                "user_id": str(config.SENPAI_QQ_ID), 
                "count": 5,
                "message_seq": "0", 
                "reverseOrder": False 
            }
            
            self.call_api("get_friend_msg_history", params, 
                        lambda d: handle_history_data(d, config.SENPAI_QQ_ID, is_group=False))

            def handle_group_list(data):
                groups = data.get('data', [])
                if not groups: return
                
                print(f"📋 获取到 {len(groups)} 个群，检查最近消息...")
                for g in groups:
                    gid = g['group_id']
                    time.sleep(0.2) 
                    self.call_api("get_group_msg_history", {"group_id": gid, "count": 5}, 
                                lambda d, gid=gid: handle_history_data(d, gid, is_group=True))

            time.sleep(2) 
            self.call_api("get_group_list", {}, handle_group_list)
    
    def get_weather_data(self, city_name="溧阳市", retries=2, timeout=15):
        lat = 31.42 
        lon = 119.49
        display_name = city_name
        
        try:
            weather_url = (
                f"https://api.open-meteo.com/v1/forecast?"
                f"latitude={lat}&longitude={lon}&"
                f"current_weather=true&temperature_unit=celsius&timezone=Asia%2FShanghai"
            )
            
            for attempt in range(retries + 1):
                try:
                    weather_response = requests.get(weather_url, timeout=timeout)
                    weather_response.raise_for_status()
                    weather_data = weather_response.json()
                    
                    current = weather_data.get('current_weather', {})
                    
                    if current:
                        temp = current['temperature']
                        wind_speed = current['windspeed']
                        weather_code = current['weathercode']
                        
                        description = self._map_weather_code(weather_code)
                        
                        return f"地点: {display_name}, 天气: {description}, 温度: {temp}°C, 风速: {wind_speed} km/h"
                    
                    self.brain.log(f"⚠️ [Weather] API returned no current weather data.")
                    return None
                    
                except requests.exceptions.ReadTimeout:
                    self.brain.log(f"❌ [Weather] Weather API timeout (Attempt {attempt+1})")
                    if attempt < retries: time.sleep(5)
                except Exception as e:
                    self.brain.log(f"❌ [Weather] Weather API error during fetch: {e}")
                    break
                    
        except Exception as e:
            self.brain.log(f"❌ [Weather] Outer error during weather fetch: {e}")
        return None

    def _map_weather_code(self, code):
        mapping = {
            0: "晴朗", 1: "多云", 2: "部分多云", 3: "多云",
            45: "雾", 48: "雾凇",
            51: "小雨", 53: "中雨", 55: "大雨",
            61: "小雨", 63: "中雨", 65: "大雨",
            71: "小雪", 73: "中雪", 75: "大雪",
            80: "阵雨", 81: "中度阵雨", 82: "剧烈阵雨",
            95: "雷暴"
        }
        return mapping.get(code, f"代码 {code} 的未知天气")

    def _get_holiday_prompt(self):
            now = datetime.now(timezone(timedelta(hours=8)))
            month_day = now.strftime("%m-%d") 
            year = now.year
            
            if month_day == "05-18":
                age = year - 2007
                return (
                    f"(System Event: TODAY IS IMPORTANT! It is Senpai's birthday (May 18th)! "
                    f"He was born in 2007, so he is turning {age} years old today. "
                    "You must be extremely happy, celebrate with him, sing a birthday song, "
                    "and express how much you love being with him. "
                    "Do NOT act like a robot, act like his loving girlfriend celebrating his special day!)"
                )

            holidays = {
                "02-14": {
                    "event": "Valentine's Day (St. Valentine)",
                    "instruction": "It's Valentine's Day! You have prepared homemade chocolate for Senpai. You are very shy but excited to give it to him. Ask him to accept your feelings."
                },
                "03-14": {
                    "event": "White Day",
                    "instruction": "It's White Day (March 14th)! This is the day boys give gifts back to girls. You are waiting expectantly to see if Senpai has prepared a return gift for you. You are a bit nervous/anxious."
                },
                "12-24": {
                    "event": "Christmas Eve",
                    "instruction": "It's Christmas Eve! The atmosphere is romantic. You want to spend the holy night with Senpai. Maybe ask him for a date or enjoy a cake together."
                },
                "12-25": {
                    "event": "Christmas Day",
                    "instruction": "Merry Christmas! It's the morning of Christmas. Greet him warmly and talk about how happy you are to spend this winter with him."
                },
                "01-01": {
                    "event": "New Year's Day",
                    "instruction": "Happy New Year! It's the first day of the year. You are wearing a Kimono (conceptually). Wish him a wonderful year ahead with you."
                },
                "05-20": {
                    "event": "520 (Chinese Valentine's Day)",
                    "instruction": "It's May 20th (520), which sounds like 'I Love You' in Chinese. Take this chance to confess your love to Senpai again boldly!"
                }
            }

            if month_day in holidays:
                cfg = holidays[month_day]
                return (
                    f"(System Event: Special Date Alert! Today is {cfg['event']}. "
                    f"{cfg['instruction']} "
                    "Combine this with the weather info to start the day.)"
                )
                
            return None
    def check_daily_weather_trigger(self):
            print("📅 [Routine] 检查每日晨间事件 (天气/节日)...")
            
            now = datetime.now(timezone(timedelta(hours=8)))
            today_str = now.strftime("%Y-%m-%d")
            current_hour = now.hour
            
            if current_hour >= 7 and self.log_data.get("last_weather_check_date") != today_str:
                print(f"     -> 新的一天 {today_str}，开始执行晨间播报...")
                
                weather_info = self.get_weather_data(city)
                weather_text = f"The current weather in {city} is: {weather_info}." if weather_info else "Weather data unavailable."
                
                holiday_prompt = self._get_holiday_prompt()
                
                final_prompt = ""
                if holiday_prompt:
                    print(f"     -> 🎉 检测到特殊节日/生日！")
                    final_prompt = (
                        f"{holiday_prompt}\n"
                        f"(System Note: Also, {weather_text} "
                        "Please combine the holiday celebration with a morning greeting about the weather.)"
                    )
                else:
                    print(f"     -> 平凡的一天。")
                    final_prompt = (
                        f"(System Event: This is the first greeting of the day (Morning). "
                        f"{weather_text} "
                        "Please greet Senpai warmly and mention the weather to start the day.)"
                    )

                self.last_event_timestamp = time.time()
                self.idle_prompt_sent = False
                self.current_idle_threshold = random.randint(1800, 3600)
                
                self.msg_queue.put(("private", int(config.SENPAI_QQ_ID), {"user_id": int(config.SENPAI_QQ_ID)}, final_prompt, None))
                
                self.log_data["last_weather_check_date"] = today_str
                save_weather_log(self.log_data)
                print(f"     -> ✅ 晨间例程完成，日志已更新为 {today_str}")
                
            else:
                pass

    def on_error(self, ws, error):
        print(f"❌ WebSocket Error: {error}")

    def on_close(self, ws, close_status_code, close_msg):
        if not self.is_shutting_down:
            print("🔌 连接断开")
            self.is_connected = False

    def on_open(self, ws):
        print("✅ 已连接到 NapCatQQ/OneBot 服务！")
        self.is_connected = True
        
        if not self.sense_manager:
            print("🚀 启动 Sasa 桌面感知模块...")
            self.sense_manager = SenseManager(self.msg_queue, config.SENPAI_QQ_ID, self) 
            self.sense_manager.start_monitoring()
        
        def delayed_startup_tasks():
            print("⏳ 启动延迟：等待 30 秒确保 Gemini 完全加载...")
            time.sleep(30) 
            print("✅ 延迟结束，开始检查启动任务。")
            
            threading.Thread(target=self.check_unread_on_startup, daemon=True).start()
            threading.Thread(target=self.check_daily_weather_trigger, daemon=True).start()
            def schedule_monitor_loop():
                while True:
                    time.sleep(60)
                    if self.is_shutting_down: break
                    try: self.check_class_schedule_trigger()
                    except Exception as e: print(f"❌ Schedule monitor error: {e}")
            threading.Thread(target=schedule_monitor_loop, daemon=True).start()

        threading.Thread(target=delayed_startup_tasks, daemon=True).start()

    def start_ws_service(self):
        def _run():
            while True:
                try:
                    self.ws = websocket.WebSocketApp(config.WS_URL, on_open=self.on_open, on_message=self.on_message, on_error=self.on_error, on_close=self.on_close)
                    self.ws.run_forever()
                    if self.is_shutting_down:
                        break 
                    print("⚠️ 连接丢失，3秒后重试...")
                    time.sleep(3)
                except KeyboardInterrupt:
                    print("🛑 程序停止"); break
                except Exception as e:
                    if not self.is_shutting_down:
                        print(f"❌ WebSocket 运行错误: {e}"); time.sleep(3)
        t = threading.Thread(target=_run, daemon=True)
        t.start()

    def trigger_summarization_and_shutdown(self):
        if self.is_shutting_down:
            return
        self.is_shutting_down = True
        
        self.brain.log("🛑 [Shutdown] 收到退出指令... 正在生成最终摘要...")

        if not os.path.exists(config.CHAT_LOG_FILE):
            self.brain.log(f"⚠️ [Shutdown] 找不到 {config.CHAT_LOG_FILE}，跳过摘要。")
            chat_history_path = None
        else:
            chat_history_path = config.CHAT_LOG_FILE

        prev_count = self.brain.send_message(
            config.SUMMARY_PROMPT, 
            None, 
            chat_history_path, 
            "", 
            is_raw_task=True 
        )
        
        if prev_count is not None:
            raw_summary_reply = self.brain.get_reply(prev_count)
            
            retry_count = 0
            MAX_RETRIES = 3
            
            while raw_summary_reply == "GET_REPLY_TIMEOUT" and retry_count < MAX_RETRIES:
                retry_count += 1
                self.brain.log(f"⏰ [Shutdown-Retry {retry_count}/{MAX_RETRIES}] 总结任务超时，正在刷新并重试...")
                
                try:
                    self.brain.page.reload()
                    self.brain.page.wait_for_timeout(5000)
                except Exception as e:
                    self.brain.log(f"❌ [Shutdown-Retry {retry_count}] 刷新页面失败: {e}")
                    raw_summary_reply = "" 
                    break 
                
                if raw_summary_reply != "": 
                    last_payload = self.brain.last_sent_payload
                    if not last_payload:
                        self.brain.log(f"❌ [Shutdown-Retry {retry_count}] 无法重试：未找到上次发送的数据。")
                        raw_summary_reply = ""
                        break
                    else:
                        prev_count_retry = self.brain.send_message(
                            last_payload["text"],
                            last_payload["image_path"],
                            last_payload["chat_log_path"],
                            last_payload["memory_summary"],
                            last_payload["is_raw_task"]
                        )
                        if prev_count_retry is None:
                            self.brain.log(f"❌ [Shutdown-Retry {retry_count}] 重试发送失败。")
                            raw_summary_reply = ""
                            break
                        else:
                            raw_summary_reply = self.brain.get_reply(prev_count_retry)
            
            if raw_summary_reply == "GET_REPLY_TIMEOUT":
                self.brain.log(f"❌ [Shutdown-Retry] 重试 {MAX_RETRIES} 次后仍然超时，放弃。")
                raw_summary_reply = ""

            summary_text = ""
            if raw_summary_reply and raw_summary_reply != "GET_REPLY_TIMEOUT":
                try:
                    match = re.search(r'[start of summary](.*)[end of summary]', raw_summary_reply, re.DOTALL | re.IGNORECASE)
                    if match:
                        summary_text = match.group(1).strip()
                        self.brain.log("✅ [Shutdown] 成功提取到总结标签内的内容。")
                    else:
                        self.brain.log("⚠️ [Shutdown] 未找到总结标签，保存原始回复（已清理）。")
                        summary_text = re.sub(r'[end of output]', '', raw_summary_reply, flags=re.IGNORECASE).strip()
                except Exception as e:
                    self.brain.log(f"❌ [Shutdown] 提取摘要时出错: {e}")
                    summary_text = raw_summary_reply 
            
            if summary_text: 
                try:
                    with open(config.MEMORY_SUMMARY_FILE, 'w', encoding='utf-8') as f:
                        f.write(summary_text)
                    self.brain.log(f"✅ [Shutdown] 最终摘要已保存到 {config.MEMORY_SUMMARY_FILE}")
                except Exception as e:
                    self.brain.log(f"❌ [Shutdown] 摘要保存失败: {e}")
            else:
                self.brain.log("⚠️ [Shutdown] 摘要内容为空，不保存。")

        
        self.brain.log("🚀 Sasa 正在关闭...")
        if self.sense_manager:
            self.sense_manager.running = False
        if self.ws:
            self.ws.close()

def console_listener(bot_client):
    print("🟢 Console listener started. Type 'exit' or 'sasa-debug'.")
    while True:
        try:
            cmd = input().strip().lower() 
            
            if cmd == 'exit':
                bot_client.brain.log("🟢 [Console] 检测到 'exit'，正在发送关机信号...")
                bot_client.msg_queue.put("SHUTDOWN_REQUEST")
                break
            
            elif cmd == 'sasa-debug':
                bot_client.brain.log("🟢 [Console] 检测到 'sasa-debug'，正在发送调试指令...")
                bot_client.last_event_timestamp = time.time()
                bot_client.idle_prompt_sent = False 
                bot_client.current_idle_threshold = random.randint(1800, 3600)
                
                bot_client.msg_queue.put((
                    "private", 
                    int(config.SENPAI_QQ_ID), 
                    {"user_id": int(config.SENPAI_QQ_ID)}, 
                    config.IDLE_DEBUG_PROMPT, 
                    None
                ))

        except (EOFError, KeyboardInterrupt):
            bot_client.brain.log("🟢 [Console] 检测到 EOF/Interrupt，发送关机信号...")
            bot_client.msg_queue.put("SHUTDOWN_REQUEST")
            break
        except Exception as e:
            break

def debug_monitor(bot_client):
    while True:
        time.sleep(30) 
        if bot_client.is_shutting_down:
            break
        try:
            elapsed = time.time() - bot_client.last_event_timestamp
            print(f"🕒 [Debug] 距离上次事件已过去: {int(elapsed)} 秒 (触发阈值: {bot_client.current_idle_threshold} 秒)")

            now_time_str = datetime.now().strftime("%H:%M")
            start = bot_client.no_debug_start
            end = bot_client.no_debug_end
            
            is_in_no_debug_time = False
            
            if start == end: 
                is_in_no_debug_time = False
            elif start < end: 
                if start <= now_time_str < end:
                    is_in_no_debug_time = True
            else: 
                if now_time_str >= start or now_time_str < end:
                    is_in_no_debug_time = True
            
            if is_in_no_debug_time:
                print(f"🕒 [Debug] 处于免打扰时段 ({start}-{end})，跳过空闲检测。")
                bot_client.last_event_timestamp = time.time() 
                bot_client.idle_prompt_sent = False 
                continue
            
            if elapsed > bot_client.current_idle_threshold and not bot_client.idle_prompt_sent:
                print(f"🔔 [Debug] 触发空闲 {bot_client.current_idle_threshold} 秒检测！")
                
                bot_client.idle_prompt_sent = True 
                bot_client.last_event_timestamp = time.time() 
                
                bot_client.msg_queue.put((
                    "private", 
                    int(config.SENPAI_QQ_ID), 
                    {"user_id": int(config.SENPAI_QQ_ID)}, 
                    config.IDLE_DEBUG_PROMPT, 
                    None
                ))
                
        except Exception as e:
            print(f"🕒 [Debug] 计时器错误: {e}")


if __name__ == "__main__":
    print("🚀 启动 Sasa Brain (OneBot 版)...")
    brain = SasaBrain()
    brain.init_models()
    brain.start_browser()
    
    print("🚀 连接 NapCatQQ...")
    bot = OneBotClient(brain)
    bot.start_ws_service()

    input_thread = threading.Thread(target=console_listener, args=(bot,), daemon=True)
    input_thread.start()
    
    debug_thread = threading.Thread(target=debug_monitor, args=(bot,), daemon=True)
    debug_thread.start()

    bot.processing_loop()
    
    print("🛑 Sasa 已退出。")
