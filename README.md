# VisionDeskAI

[English](README.md) | [中文](README_ZH.md)

[![Python](https://img.shields.io/badge/python-%E2%89%A53.10-brightgreen)](https://www.python.org/)
[![license](https://img.shields.io/github/license/Jimmy1-arch/VisionDeskAI)](LICENSE)

## Your AI Assistant, Always On

A true desktop assistant shouldn't make you wait. VisionDeskAI is a real-time, desktop-integrated AI voice agent that stays in the background and is always ready. 

Powered by **AssemblyAI** for state-of-the-art voice transcription and **PySide6** for a seamless, cross-platform desktop UI, VisionDeskAI acts as your ever-present companion.

## Core Features

- **Real-time Voice Processing**: High accuracy speech-to-text with continuous chunk-based processing via `pyaudio`.
- **Desktop UI Integration**: A sleek, unobtrusive UI built on PySide6 that can float on your screen.
- **Push-to-Talk & Always Listening**: Flexible audio capture tailored to your preferences.
- **Extensible Architecture**: Easy to connect to LLMs or custom desktop automation tools.

## Installation

Ensure you have Python 3.10+ and a working microphone setup.

1. **Clone the repository**:
```bash
git clone https://github.com/Jimmy1-arch/VisionDeskAI.git
cd VisionDeskAI
```

2. **Install dependencies**:
```bash
pip install -r requirements.txt
```
*(Make sure to also install PyAudio prerequisites if needed on your OS)*

## Get your API Key

VisionDeskAI uses AssemblyAI for transcription. 
Sign up at [AssemblyAI](https://www.assemblyai.com/) to get your free API key.

1. Set the API key in your environment variables:
```bash
export ASSEMBLYAI_API_KEY="your-api-key"
```

## Quick Start

Run the application:
```bash
python main.py
```

## License

This project is open-sourced under the [MIT License](LICENSE).
