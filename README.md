<div align="center">
  <img src="https://via.placeholder.com/800x200/000000/FFFFFF/?text=VisionDeskAI" alt="VisionDeskAI Hero Image">
  
  # VisionDeskAI
  
  **Your AI Desktop Assistant, Always On, Always Ready**
  
  [![Python](https://img.shields.io/badge/python-%E2%89%A53.10-brightgreen)](https://www.python.org/)
  [![license](https://img.shields.io/github/license/Jimmy1-arch/VisionDeskAI)](LICENSE)
</div>

---

## 🙋‍♂️ What is VisionDeskAI? (For Everyone)

Have you ever wished you could just talk to your computer and have it show you exactly where to click? 

**VisionDeskAI** is a smart, transparent assistant that lives on your Windows desktop. It can see what's on your screen, listen to your questions, and physically guide your mouse to the right buttons or settings. 

### Why use it?
- **Step-by-step physical guidance**: Instead of just giving you a text answer, it draws an arrow on your screen pointing to the exact button you need to click.
- **Voice Controlled**: Just hold a hotkey, ask a question (e.g. *"How do I change my background?"*), and it will guide you.
- **Always Ready**: It stays invisible in the background until you need it, ensuring your computer doesn't slow down.

*(Below is a placeholder for your actual app screenshot/recording. Replace `docs/demo.gif` with your actual demo!)*
<div align="center">
  <img src="https://via.placeholder.com/800x400/1E1E1E/FFFFFF/?text=Your+App+Screenshot/GIF+Here" alt="VisionDeskAI Demo">
</div>

---

## 💻 For Developers & Contributors

VisionDeskAI is a highly responsive, event-driven desktop application built with **PySide6** and powered by **Google Gemini** (Vision) and **AssemblyAI** (Voice). 

We designed it to be fully extensible. Want to understand the internal multi-threaded architecture, coordinate normalization, or how we achieve 60fps UI rendering while making network calls? 

👉 **[Read the Developer & Architecture Guide](ARCHITECTURE.md)**

### 🚀 Quick Setup (For Developers)

#### 1. Prerequisites
- **Python 3.10** or higher
- **Git**
- A working microphone

#### 2. Clone & Install
```bash
git clone https://github.com/Jimmy1-arch/VisionDeskAI.git
cd VisionDeskAI

# Set up virtual environment
python -m venv venv
.\venv\Scripts\activate  # Windows

# Install dependencies
pip install -r requirements.txt
```
> **Note**: PyAudio might require C++ Build Tools on Windows.

#### 3. Configuration
You will need an **AssemblyAI API Key** for voice transcription and a **Google Gemini API Key** for the vision AI.
Set them in your environment variables or in a `.env` file in the root directory:

```env
ASSEMBLYAI_API_KEY=your-assemblyai-key
GEMINI_API_KEY=your-gemini-key
```

#### 4. Run the App
```bash
python main.py
```

## 📜 License
Open-sourced under the [MIT License](LICENSE).