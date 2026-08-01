# VisionDeskAI

[English](README.md) | [中文](README_ZH.md)

[![Python](https://img.shields.io/badge/python-%E2%89%A53.10-brightgreen)](https://www.python.org/)
[![license](https://img.shields.io/github/license/Jimmy1-arch/VisionDeskAI)](LICENSE)

## 始终在线的 AI 桌面助手

真正的桌面助手不应该让你等待。VisionDeskAI 是一款实时的、深度集成的 AI 语音代理，它在后台静静等待，随时准备为你服务。

借助 **AssemblyAI** 提供的一流语音转写技术和 **PySide6** 构建的无缝跨平台桌面 UI，VisionDeskAI 是你形影不离的工作伙伴。

## 核心特性

- **实时语音处理**：通过 `pyaudio` 进行连续分块处理，实现高精度语音转文本。
- **桌面 UI 深度集成**：基于 PySide6 构建的时尚、非侵入式悬浮 UI。
- **即按即说与持续监听**：支持灵活的音频采集方式，满足你的不同需求。
- **高度可扩展架构**：轻松连接各种 LLM 或自定义桌面自动化工具。

## 安装指南

请确保你已安装 Python 3.10+ 并拥有正常工作的麦克风设备。

1. **克隆仓库**：
```bash
git clone https://github.com/Jimmy1-arch/VisionDeskAI.git
cd VisionDeskAI
```

2. **安装依赖**：
```bash
pip install -r requirements.txt
```
*（如果你遇到问题，请确保在你的操作系统上安装了 PyAudio 的前置依赖）*

## 获取 API Key

VisionDeskAI 使用 AssemblyAI 进行语音转写。
前往 [AssemblyAI](https://www.assemblyai.com/) 注册并获取免费的 API Key。

1. 将 API Key 设置到环境变量中：
```bash
export ASSEMBLYAI_API_KEY="your-api-key"
```

## 快速开始

启动应用程序：
```bash
python main.py
```

## 开源协议

本项目采用 [MIT 协议](LICENSE) 开源。
