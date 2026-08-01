<div align="center">
  <img src="https://via.placeholder.com/800x200/000000/FFFFFF/?text=VisionDeskAI" alt="VisionDeskAI Hero Image">
  
  # VisionDeskAI
  
  **始终在线、随时待命的 AI 桌面助手**
  
  [English](README.md) | [中文](README_ZH.md)
  
  [![Python](https://img.shields.io/badge/python-%E2%89%A53.10-brightgreen)](https://www.python.org/)
  [![license](https://img.shields.io/github/license/Jimmy1-arch/VisionDeskAI)](LICENSE)
</div>

---

## ⚡ 简介

真正的桌面助手不应该让你等待。**VisionDeskAI** 是一款实时的、深度集成的 AI 语音代理，它在后台静静等待，随时准备为你服务。

借助 **AssemblyAI** 提供的一流语音转写技术和 **PySide6** 构建的无缝跨平台桌面 UI，VisionDeskAI 是你形影不离的工作伙伴。

*(下方为演示动图占位符。请将 `docs/demo.gif` 替换为您实际的软件运行动图！)*

<div align="center">
  <img src="https://via.placeholder.com/800x400/1E1E1E/FFFFFF/?text=Your+App+Screenshot/GIF+Here" alt="VisionDeskAI Demo">
</div>

## 🏗️ 架构设计

VisionDeskAI 采用了高响应的多线程架构，确保在实时处理音频时，桌面 UI 绝对不会卡顿。

```mermaid
graph TD
    subgraph 前端 [桌面 UI]
        UI[PySide6 主程序]
        Widget[桌面悬浮组件]
        UI --- Widget
    end

    subgraph 音频子系统
        Mic[用户麦克风]
        PyA[PyAudio 音频采集]
        Thread[VoiceListener 独立线程]
        
        Mic -->|原始音频流| PyA
        PyA -->|1024 帧/块| Thread
    end

    subgraph 云端服务
        AAI[AssemblyAI 实时 API]
    end

    Thread -->|数据流式传输| AAI
    AAI -->|实时语音转写结果| UI
    UI -->|执行指令| Action[本地脚本与操作]
    
    style 前端 fill:#1e1e1e,stroke:#333,stroke-width:2px,color:#fff
    style 音频子系统 fill:#003366,stroke:#005599,stroke-width:2px,color:#fff
    style 云端服务 fill:#336600,stroke:#559900,stroke-width:2px,color:#fff
```

## ✨ 核心特性

- 🎙️ **实时语音处理**：通过 `pyaudio` 进行连续分块处理，实现高精度语音转文本。
- 💻 **桌面 UI 深度集成**：基于 PySide6 构建的时尚、非侵入式悬浮 UI。
- ⌨️ **即按即说与持续监听**：支持灵活的音频采集方式，满足你的不同需求。
- 🔌 **高度可扩展架构**：轻松连接各种 LLM 或自定义桌面自动化工具。

## 🚀 安装与配置

### 1. 环境准备
- **Python 3.10** 及以上版本
- 操作系统中已安装 **Git**
- 可正常使用的麦克风

### 2. 克隆项目
```bash
git clone https://github.com/Jimmy1-arch/VisionDeskAI.git
cd VisionDeskAI
```

### 3. 配置虚拟环境 (推荐)
```bash
python -m venv venv

# Windows 环境:
.\venv\Scripts\activate
# macOS/Linux 环境:
source venv/bin/activate
```

### 4. 安装依赖
```bash
pip install -r requirements.txt
```
> **Windows 用户注意事项**: 安装 PyAudio 可能需要 C++ 编译工具。如果 `pip install pyaudio` 失败，可以通过下载编译好的 `.whl` 文件或使用 `pipwin install pyaudio` 来安装。

### 5. 环境变量配置

VisionDeskAI 依赖 AssemblyAI 进行语音转写。
请前往 [AssemblyAI](https://www.assemblyai.com/) 注册并获取免费的 API Key。

配置环境变量：

**Windows (命令提示符 CMD):**
```cmd
set ASSEMBLYAI_API_KEY=your-api-key
```

**Windows (PowerShell):**
```powershell
$env:ASSEMBLYAI_API_KEY="your-api-key"
```

**macOS/Linux:**
```bash
export ASSEMBLYAI_API_KEY="your-api-key"
```

## 🎮 开始使用

环境配置完成后，在根目录直接运行启动脚本即可：

```bash
python main.py
```
*(此时桌面会显示悬浮小工具，您可以开始与您的 AI 助手进行互动。)*

## 🤝 参与贡献

欢迎任何形式的贡献、问题反馈和新功能建议！
请前往 [Issues 页面](https://github.com/Jimmy1-arch/VisionDeskAI/issues) 留言。

## 📜 开源协议

本项目采用 [MIT 协议](LICENSE) 开源。