<div align="center">
  <img src="https://via.placeholder.com/800x200/000000/FFFFFF/?text=VisionDeskAI" alt="VisionDeskAI Hero Image">
  
  # VisionDeskAI
  
  **Your AI Desktop Assistant, Always On, Always Ready**
  
  [English](README.md) | [中文](README_ZH.md)
  
  [![Python](https://img.shields.io/badge/python-%E2%89%A53.10-brightgreen)](https://www.python.org/)
  [![license](https://img.shields.io/github/license/Jimmy1-arch/VisionDeskAI)](LICENSE)
</div>

---

## ⚡ Introduction

A true desktop assistant shouldn't make you wait. **VisionDeskAI** is a real-time, desktop-integrated AI voice agent that stays in the background and is always ready. 

Powered by **AssemblyAI** for state-of-the-art voice transcription and **PySide6** for a seamless, cross-platform desktop UI, VisionDeskAI acts as your ever-present companion.

*(Below is a placeholder for your actual app screenshot/recording. Replace `docs/demo.gif` with your actual demo!)*

<div align="center">
  <img src="https://via.placeholder.com/800x400/1E1E1E/FFFFFF/?text=Your+App+Screenshot/GIF+Here" alt="VisionDeskAI Demo">
</div>

## 🏗️ Architecture

VisionDeskAI uses a highly responsive, multi-threaded architecture to ensure that the UI never freezes while audio is being processed in real-time.

```mermaid
graph TD
    subgraph Frontend [Desktop UI]
        UI[PySide6 Application]
        Widget[Floating Desktop Widget]
        UI --- Widget
    end

    subgraph Audio Subsystem
        Mic[User Microphone]
        PyA[PyAudio Capture]
        Thread[VoiceListener QThread]
        
        Mic -->|Raw Audio| PyA
        PyA -->|1024 frames/chunk| Thread
    end

    subgraph Cloud Services
        AAI[AssemblyAI Realtime API]
    end

    Thread -->|Stream Chunks| AAI
    AAI -->|Live Transcription| UI
    UI -->|Execute| Action[Local Scripts / Actions]
    
    style Frontend fill:#1e1e1e,stroke:#333,stroke-width:2px,color:#fff
    style Audio Subsystem fill:#003366,stroke:#005599,stroke-width:2px,color:#fff
    style Cloud Services fill:#336600,stroke:#559900,stroke-width:2px,color:#fff
```

## ✨ Core Features

- 🎙️ **Real-time Voice Processing**: High accuracy speech-to-text with continuous chunk-based processing via `pyaudio`.
- 💻 **Desktop UI Integration**: A sleek, unobtrusive UI built on PySide6 that can float on your screen.
- ⌨️ **Push-to-Talk & Always Listening**: Flexible audio capture tailored to your preferences.
- 🔌 **Extensible Architecture**: Easy to connect to LLMs or custom desktop automation tools.

## 🚀 Installation & Setup

### 1. Prerequisites
- **Python 3.10** or higher
- **Git** installed on your system
- A working microphone

### 2. Clone the Repository
```bash
git clone https://github.com/Jimmy1-arch/VisionDeskAI.git
cd VisionDeskAI
```

### 3. Setup Virtual Environment (Recommended)
```bash
python -m venv venv

# On Windows:
.\venv\Scripts\activate
# On macOS/Linux:
source venv/bin/activate
```

### 4. Install Dependencies
```bash
pip install -r requirements.txt
```
> **Note for Windows Users**: PyAudio might require C++ Build Tools. If `pip install pyaudio` fails, download the pre-compiled `.whl` from Christoph Gohlke's repository or run `pipwin install pyaudio`.

### 5. Configuration

VisionDeskAI uses AssemblyAI for transcription. 
Sign up at [AssemblyAI](https://www.assemblyai.com/) to get your free API key.

Set the API key in your environment variables:

**Windows (Command Prompt):**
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

## 🎮 Usage

Once configured, simply run the application from the root directory:

```bash
python main.py
```
*(The desktop widget will appear, and you can start interacting with your assistant).*

## 🤝 Contributing

Contributions, issues and feature requests are welcome!
Feel free to check [issues page](https://github.com/Jimmy1-arch/VisionDeskAI/issues). 

## 📜 License

This project is open-sourced under the [MIT License](LICENSE).
