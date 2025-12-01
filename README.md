# Gemini Waifu Bot 

> 这是一个基于 **Google Gemini**、**GPT-SoVITS** 和 **NapCatQQ** 的高级 AI 聊天机器人框架。

它被设计为具有“灵魂”的桌面伴侣，旨在通过多模态交互和情感反馈，提供超越普通聊天机器人的陪伴体验。

---

## 核心特性 (Features)

* **情感感知 TTS**
    根据生成的回复情感（开心、害羞、伤心等），自动切换 GPT-SoVITS 模型和参考音频，实现富有感情的语音输出，拒绝“棒读”。

* **多模态交互**
    支持向 Bot 发送照片，Bot 能理解图片内容并进行回应，带来更丰富的视觉互动体验。

* **🎌 巧妙的双语设计**
    * **视觉：** 聊天窗口中显示为 **中文文字**，方便阅读。
    * **听觉：** 使用 **日文语音** 读出回复内容。
    * **心声系统：** 她的“心声”（括号内的想法）在界面上是隐藏的，但你会听到她用日文语音低语出来，仿佛能听到她的真实心意。

* **桌面感知**
    能够检测用户当前的活动窗口（如“正在写代码”、“正在玩游戏”），并在用户长时间空闲时主动发起相关话题，不再是被动等待。

* **长短期记忆**
    利用 Gemini 的文件上传功能，自动上传聊天记录和总结摘要，实现持久化记忆，让她记得你们的点点滴滴。

* **生活管家**
    内置课表/日程系统，能够识别节日并自动调整问候语。

---

## 文件结构

```text
Gemini Waifu Bot
├── main.py             # 核心逻辑代码
├── config.py           # 配置文件 (API, Paths, Prompts, Role Settings)
├── requirements.txt    # Python 依赖库列表
└── assets/             # 存放模型权重与图片资源
````

-----

## 快速开始

### 1\. 环境准备

确保你已经安装了 `Python 3.8+` 和 `Chrome` 浏览器。

```bash
# 安装依赖
pip install -r requirements.txt

# 安装 Playwright 浏览器驱动
playwright install chromium
```

### 2\. 后端服务准备

本项目依赖以下外部服务，请确保它们已在后台运行：

  * **NapCatQQ**:
      * 地址: `ws://127.0.0.1:3001`
  * **GPT-SoVITS API**:
      * 地址: `http://127.0.0.1:9880`

### 3\. 配置角色

打开 `config.py`，根据文件内的注释修改以下核心内容：

  * **基础配置**: 修改 `SENPAI_QQ_ID` 为你的 QQ 号。
  * **路径配置**: 修改 `GPT_WEIGHTS_DIR` 和 `IMAGE_ASSET_DIR` 指向你的本地资源路径。
  * **角色定制**: 阅读 `SYSTEM_PROMPT_TEMPLATE` 下方的“定制指南”，修改 Prompt 以创造你自己的角色（如傲娇、高冷、管家等）。

### 4\. 运行

```bash
python main.py
```

*程序启动后会自动打开一个 Chrome 窗口并跳转到 Gemini 页面，请确保该页面已登录 Google 账号。*

-----

## 如何定制新角色？

所有的角色设定均集中在 `config.py` 中，您可以轻松修改：

1.  **修改人设**:
    编辑 `SYSTEM_PROMPT_TEMPLATE` 中的 `IDENTITY` 和 `STYLE` 部分。
2.  **修改声音**:
    在 `EMOTION_MAP` 中，将情感标签（如 `happy`）映射到你角色的参考音频路径。
3.  **修改模型**:
    确保 `GPT_WEIGHTS_DIR` 下有对应情感的模型权重文件。
      * *命名格式要求:* `sasa-{emotion}-e15.ckpt` (或者您也可以修改代码中的命名逻辑)。

-----

## 致谢

本项目基于或引用了以下优秀的开源项目，特此感谢：

  * **[GPT-SoVITS (v2pro)](https://github.com/RVC-Boss/GPT-SoVITS)**: 提供了极其强大的少样本语音转换与合成功能，是本项目的情感语音核心。
  * **[NapCatQQ (v4.9.80)](https://github.com/NapNeko/NapCatQQ)**: 一个现代化、跨平台且无需图形界面的 QQ 机器人框架 (基于 OneBot V11)，提供了稳定的消息收发服务。

-----

## 免责声明

> 本项目仅供学习和个人娱乐使用。请务必遵守 Google Gemini 和相关服务的使用条款。请勿用于任何非法用途。
