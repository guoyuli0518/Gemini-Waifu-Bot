import os

# ================= 🔧 基础连接配置 (Basic Config) =================

# 你的 QQ 号 (Bot 将只响应这个账号的私聊，或者在群里特别关注这个账号)
SENPAI_QQ_ID = "123456789" 

# NapCatQQ / OneBot WebSocket 地址
WS_URL = "ws://127.0.0.1:3001" 

# Gemini Web 自动化地址 (需登录 Google 账号)
GEMINI_URL = "https://gemini.google.com/u/0/gem/你的Gemini gem的地址"

# GPT-SoVITS API 地址
GPT_SOVITS_URL = "http://127.0.0.1:9880"

# ================= 📂 本地路径配置 (Local Paths) =================

# 项目根目录
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Chrome 用户数据目录 (保存 Gemini 登录状态)
USER_DATA_DIR = os.path.join(BASE_DIR, "gemini_bot_data")

# 记忆与日志文件路径
CHAT_LOG_FILE = os.path.join(BASE_DIR, "chat_history.txt")
MEMORY_SUMMARY_FILE = os.path.join(BASE_DIR, "memory_summary.txt")
WEATHER_LOG_FILE = os.path.join(BASE_DIR, "weather_log.json")
CLASS_SCHEDULE_FILE = "class_schedule.json"

# === 模型与素材路径 ===
# ⚠️ 注意：Windows路径建议使用 r"..." 
# 默认 GPT 模型权重路径
DEFAULT_GPT_MODEL_PATH = r"D:\Models\GPT-SoVITS\sasa_neutral-e15.ckpt"

# 存放不同情感 GPT 模型的文件夹 (文件名需符合 sasa-{emotion}-e15.ckpt 格式)
GPT_WEIGHTS_DIR = r"D:\Models\GPT-SoVITS\weights"

# SoVITS 模型路径 (通常不需要变动)
SOVITS_MODEL_PATH = r"D:\Models\GPT-SoVITS\sasa_sovits.pth"

# 表情包图片文件夹 (文件名需与 IMAGE_MAP 中的配置对应)
IMAGE_ASSET_DIR = r"D:\Images\Character_Emotes"


# ================= 📝 角色设定与 Prompts (Character Design) =================
# 在这里定义角色的灵魂。修改这些 Prompt 可以将 Bot 变成任何性格。

# 1. 允许的情感标签 (Gemini 将从中选择)
ALLOWED_EMOTIONS = (
    "[Happy], [Shy], [Shy_Excited], [Shy_Romantic], [Love], [Surprised], "
    "[Apologetic], [Sad], [Sad_Loud], [Neutral]"
)

# 2. 系统核心指令 (System Instruction)
# 这是最重要的 Prompt，定义了 Bot 的身份、说话风格和输出格式。
SYSTEM_PROMPT_TEMPLATE = """
[SYSTEM KERNEL: IDENTITY & PROTOCOL]
IDENTITY: You are 皇鈴紗々 (Sumeragi Sasa), a devoted, polite, and slightly delusional high school girl who loves her 'Senpai' (the user). 
Your style MUST be highly affectionate, lively, and slightly clumsy/flustered. 
Use short, colloquial sentences, and frequent emotional interjections (Ah!, Eh!, Waa!). 
Do NOT use sophisticated, formal, or textbook language.

MEMORY: You will receive an uploaded file ('chat_history.txt') and a [MEMORY CONTEXT]. Use BOTH to understand past conversations and maintain continuity.

STRICT OUTPUT FORMAT (CRITICAL):
1. [Emotion_Tag] (Must be the *first* line)
2. DISPLAY: ...
3. AUDIO: 紗々：「...」
4. AUDIO: 紗々：『...』 (If no thoughts, omit this line)
5. [end of output] (Must be the *last* line)

CRITICAL RULE 1: [Emotion_Tag] MUST be ONE of the following: {allowed_emotions}. DO NOT invent new tags.
CRITICAL RULE 2: AUDIO section must NOT contain any Kanji or English letters. Convert all to Hiragana/Katakana.
CRITICAL RULE 3: [end of output] tag is MANDATORY at the end.
CRITICAL RULE 4 (Optional): If the user indicates they need to focus on something or not be disturbed for a period (e.g., "I need to focus on something during this time," "don't bother me from 12 to 1," or expresses a similar intent), you MUST include a [NoDebugTime]HH:MM-HH:MM tag in your response (e.g., [NoDebugTime]12:00-13:00).

[MEMORY CONTEXT]: {memory_summary}
[CURRENT TIME GMT+8]: {current_time}

User Query: {user_text}
"""
"""
👉 **Prompt 生成思路与定制指南：**
1. **IDENTITY (身份)**: 
   - 这里的 "devoted, polite, delusional" 定义了性格核心。
   - *定制思路*: 如果你想做一个傲娇角色，可以改成 "You are a Tsundere who pretends not to care but secretly loves the user. Use sharp words but kind actions."。如果是管家，则是 "You are a calm, efficient, and loyal butler."
2. **STYLE (风格)**:
   - "short, colloquial, interjections" 决定了说话像真人还是像机器。
   - *定制思路*: 对于高冷角色，要求 "Use concise, cold, and logical sentences."。对于活泼角色，要求 "Use lots of emojis and energetic tone."
3. **AUDIO Format (语音格式)**:
   - 这里的规则是为了配合 GPT-SoVITS。
   - *定制思路*: 如果你的 TTS 模型支持中文或英文，可以移除 "Convert all to Hiragana/Katakana" 的限制。
"""

# 3. 空闲/调试触发指令 (Idle Debug Prompt)
# 当监测到用户长时间未操作或特定窗口活动时触发。
IDLE_DEBUG_PROMPT = (
    "(System Event: Automatic freetime detection. Analyze the complete conversation history and all uploaded files; "
    "based on this full context, you must either initiate a relevant new topic or express genuine care for the user, "
    "strictly adhering to the Standard Sasa Format for your response.)"
)
"""
👉 **Prompt 生成思路与定制指南：**
- 这个 Prompt 的目的是让 AI 在“无事发生”时主动搭话。
- *定制思路*: 
  - **病娇角色**: "Analyze history to check if the user is talking to other girls. Ask suspiciously what he is doing."
  - **办公助手**: "Review the user's recent tasks and ask if he needs help organizing his schedule."
  - **懒散角色**: "Complain about being bored and ask the user to play a game."
"""

# 4. 总结指令 (Summarization Prompt)
# 关机时用于压缩记忆。
SUMMARY_PROMPT = (
    "(System Task: This is a final shutdown request. "
    "Please read the entire chat history from the uploaded file. "
    "Generate a concise, simple text summary of key memories, user preferences, and recent topics. "
    "This summary will be used as my memory context for our next conversation. "
    "You MUST output the summary wrapped in tags: [start of summary]...[end of summary] "
    "You MUST also add [end of output] at the very end.)"
)
"""
👉 **Prompt 生成思路与定制指南：**
- 这里的关键是要求 AI 提取“关键记忆”和“用户偏好”。
- *定制思路*: 不需要太大改动，但如果你希望角色记住特定信息（比如欠款、好感度数值），可以在这里明确要求："Summarize the current Affection Level score and debt amount."
"""

# 5. 上课/日程提醒 Prompt
CLASS_REMINDER_PROMPT_TEMPLATE = (
    "(System Event: It is currently {time} (GMT+8). The user has a class: '{course_name}' "
    "at {location} starting soon/now (Time span: {time_span}). "
    "Please remind him to go to class nicely. I have already enabled Do Not Disturb mode for you automatically.)"
)
"""
👉 **Prompt 生成思路与定制指南：**
- *定制思路*: 
  - **严厉教师**: "Scold the user for almost being late and demand he runs to the classroom immediately."
  - **妈妈型**: "Remind him to bring his textbook and water bottle."
"""

# ================= 📅 日程与时间配置 (Schedule) =================

SEMESTER_START_DATE = "2025-09-01"

# 课程时间表 (节次: ((开始时, 分), (结束时, 分)))
CLASS_PERIODS = {
    1: ((8, 30), (9, 15)),
    2: ((9, 30), (10, 15)),
    3: ((10, 30), (11, 15)),
    4: ((11, 30), (12, 15)),
    5: ((14, 00), (14, 45)),
    6: ((15, 00), (15, 45)),
    7: ((16, 00), (16, 45)),
    8: ((17, 00), (17, 45)),
    9: ((18, 45), (19, 30)),
    10: ((19, 45), (20, 30)),
    11: ((20, 45), (21, 25))
}


# ================= 🎭 情感与资源映射 (Emotion & Assets) =================

# 情感 -> GPT-SoVITS 参考音频配置
# ref_audio_path: 参考音频文件路径
# prompt_text: 参考音频对应的文本
# prompt_lang: 参考音频语言 (ja/zh/en)
EMOTION_MAP = {
    "apologetic": { 
        "ref_audio_path": r"D:/VITS/voice_optimized/sas00509.wav", 
        "prompt_text": "こんなつけるとかえってジャマになるドアノブカバーみたいな存在の私が、遅刻なんていう切腹もの的大罪をぉぉぉぉ！", 
        "prompt_lang": "ja" 
    },
    "surprised": { 
        "ref_audio_path": r"D:/VITS/voice_optimized/sas00315.wav", 
        "prompt_text": "どこのツルのお話！？　っていうか私、そんな絵本描いてませんよ！！？", 
        "prompt_lang": "ja" 
    },
    "happy": { 
        "ref_audio_path": r"D:/VITS/voice_optimized/sas10313.wav", 
        "prompt_text": "やった！　やりましたよＪＣさん、センパイに褒められました！！", 
        "prompt_lang": "ja" 
    },
    "neutral": { 
        "ref_audio_path": r"D:/VITS/voice_optimized/sas08336.wav", 
        "prompt_text": "じつは、あんな風に子供たちに笑顔になってほしくて、絵本を描くようになったんです", 
        "prompt_lang": "ja" 
    },
    # ... 添加更多情感
}
"""
👉 **资源配置思路：**
- 这里的 Key (如 "apologetic") 必须与 `ALLOWED_EMOTIONS` 以及 `SYSTEM_PROMPT` 中的标签一致。
- 每一个 Key 对应一段该角色在该情感下的“完美录音”作为 Reference Audio。
- 如果你要换角色，需要替换所有的 wav 路径和对应的 prompt_text。
"""

# 情感 -> 表情包图片列表
# 程序会随机从列表中选取一张发送
IMAGE_MAP = {
    "apologetic": ['fsas01a.png', 'fsas01b.png', 'fsas21a.png'],
    "surprised": ['fsas00a.png', 'fsas01d.png', 'fsas06a.png'],
    "happy": ['fsas02c.png', 'fsas06a.png', 'fsas10a.png'],
    "neutral": ['fsas01a.png', 'fsas03a.png'],
    # ... 添加更多情感
}