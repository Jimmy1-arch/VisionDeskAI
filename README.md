<div align="center">
  <!-- <img src="https://via.placeholder.com/800x200/000000/FFFFFF/?text=VisionDeskAI" alt="VisionDeskAI Hero Image"> -->
    <img width="481" height="362" alt="Screenshot 2026-08-01 223337" src="https://github.com/user-attachments/assets/73ade746-cab3-4a55-b6b2-247fa7b10564" />
  <!-- # VisionDeskAI -->
  <br>
  
  **Your AI Desktop Assistant, Always On, Always Ready**
  
  [![Python](https://img.shields.io/badge/python-%E2%89%A53.10-brightgreen)](https://www.python.org/)
  [![PySide6](https://img.shields.io/badge/PySide6-GUI-blue.svg)](https://wiki.qt.io/Qt_for_Python)
  [![license](https://img.shields.io/github/license/Jimmy1-arch/VisionDeskAI)](LICENSE)
</div>

---

## 🙋‍♂️ What is VisionDeskAI?

**Have you ever wished you could just talk to your computer and have it show you exactly where to click?**

**VisionDeskAI** is a smart, transparent assistant that lives on your Windows desktop. It can see what's on your screen, listen to your questions, and physically guide your mouse to the right buttons or settings. 

Instead of just giving you a text answer, it draws a glowing UI element on your screen pointing to the exact button you need to click, while explaining the steps out loud.

*(Below is a placeholder for your actual app screenshot/recording. Replace `docs/demo.gif` with your actual demo!)*
<div align="center">
  <img width="257" height="317" alt="Screenshot 2026-07-25 115012" src="https://github.com/user-attachments/assets/85011fac-46c2-4ee5-a493-43d19d6be97e" />

</div>

---

## ✨ Core Features

- 🖱️ **Physical Mouse Tracking**: Analyzes your screen and physically points to the UI element you need to interact with.
- 🎙️ **Real-time Voice Processing**: Uses AssemblyAI for high-accuracy speech-to-text with continuous chunk-based processing via `pyaudio`.
- 👁️ **Computer Vision Integration**: Captures high-speed desktop screenshots and uses Google Gemini to locate buttons, menus, and text on your screen.
- 💻 **Desktop UI Integration**: A sleek, unobtrusive, transparent UI built on PySide6 that can float on your screen.
- 🗣️ **Asynchronous Voice Output**: Uses Microsoft Edge TTS to stream the AI's instructions to you in real-time for zero-perceived latency.
- ⚡ **Zero-Latency Capture**: Pre-fetches screenshots the millisecond you stop speaking for lightning-fast AI vision.
- 🖥️ **Multi-Monitor Support**: Automatically detects which monitor your mouse is on and seamlessly scales AI coordinates to that specific screen.
- ⌨️ **Global Hotkeys**: Control the assistant seamlessly via system-wide keyboard hooks, no matter what app you are currently using.
- 🗄️ **Local Database Persistence**: Seamlessly logs all your interactions (text, voice, and camera) to a local SQLite database using SQLAlchemy, with full session tracking (no external database server needed!).
- 📜 **History Browser UI**: Easily revisit past sessions day-by-day, view AI response times, and pop out full-resolution camera captures directly from the interface.

---

## 🏗️ System Architecture

VisionDeskAI follows a **Component-Based, Event-Driven Desktop Architecture**. It acts as a thick client connecting to Cloud AI APIs while maintaining a fluid 60fps interface.

```mermaid
graph TD
    subgraph Frontend [Desktop UI Layer]
        UI[PySide6 AppController]
        Widget[Floating Assistant Widget]
        Bubble[Speech Bubble Widget]
        Cam[Camera Preview Widget]
        Hist[History Browser UI]
        UI --- Widget
        UI --- Bubble
        UI --- Cam
        UI --- Hist
    end

    subgraph Hardware Layer
        Mic[System Microphone]
        Mouse[Physical Mouse]
        Screen[Desktop Screen]
        Hotkeys[Global Keyboard Hooks]
        
        Mic -->|Audio Input| PyA[PyAudio]
        Mouse -->|Click Events| Pynput[pynput]
        Screen -->|Pixels| Mss[mss Screen Capture]
    end

    subgraph Core Logic
        VoiceThread[VoiceListener QThread]
        AIThread[AIWorker QThread]
        MouseThread[MouseClickListener QThread]
        DB[DatabaseService SQLAlchemy]
        Storage[Local Image Persistence]
    end

    subgraph Cloud AI APIs
        AAI[AssemblyAI STT]
        Gemini[Google Gemini 3.1 Flash Lite]
        EdgeTTS[Microsoft Edge TTS]
    end

    PyA --> VoiceThread
    VoiceThread -->|Stream| AAI
    AAI -->|Text| UI
    
    Hotkeys -->|Trigger| UI
    Mss -->|Image| UI
    
    UI -->|Image + Prompt| AIThread
    AIThread -->|Request| Gemini
    Gemini -->|Bounding Box + Text| UI
    
    UI -->|Text| EdgeTTS
    UI -->|Wait for Click| MouseThread
    Pynput -.-> MouseThread
    
    UI -->|Log Interaction| DB
    UI -->|Save Image| Storage
    DB -.->|Read/Write| Storage
    
    style Frontend fill:#1e1e1e,stroke:#333,stroke-width:2px,color:#fff
    style Hardware Layer fill:#2a2a2a,stroke:#444,stroke-width:2px,color:#fff
    style Core Logic fill:#003366,stroke:#005599,stroke-width:2px,color:#fff
    style Cloud AI APIs fill:#336600,stroke:#559900,stroke-width:2px,color:#fff
```

---

## 🔄 Interaction Workflows

### 1. The Multi-Step Voice Query Workflow

Here is exactly what happens under the hood when a user asks a question (e.g., *"How do I change my wallpaper?"*).

```mermaid
sequenceDiagram
    actor User
    participant Hotkey as Keyboard (Global Hook)
    participant UI as AppController
    participant Voice as VoiceListener
    participant AAI as AssemblyAI
    participant Gemini as Google Gemini
    participant TTS as TTSService

    User->>Hotkey: Holds Ctrl+Q
    Hotkey->>UI: Emit on_voice_down
    UI->>Voice: Start Recording Microphone
    User->>Voice: "How do I change my wallpaper?"
    User->>Hotkey: Releases Ctrl+Q
    Hotkey->>UI: Emit on_voice_up
    UI->>Voice: Stop Recording
    Voice->>AAI: Send Audio File Bytes
    AAI-->>Voice: Return Transcribed Text
    Voice->>UI: Emit finished(text)
    UI->>UI: Capture Desktop Screenshot (mss)
    UI->>Gemini: Send Text + Base64 Screenshot
    Gemini-->>UI: JSON (Target Coordinates & Spoken Response)
    UI->>UI: Move Assistant Widget to Coordinates
    UI->>TTS: Stream Spoken Response text
    TTS-->>User: Plays Audio explanation
```

### 2. Coordinate Normalization Algorithm

When Gemini analyzes the screenshot, it returns a bounding box normalized from `0` to `1000`. VisionDeskAI translates this back into absolute screen coordinates to ensure pinpoint accuracy on any display resolution.

```mermaid
flowchart LR
    A[Gemini JSON Response\nymin: 100, xmin: 200\nymax: 150, xmax: 300] --> B[Normalize 0-1000 to Screen Size]
    B --> C[Calculate Center X\nCalculate Bottom Y]
    C --> D[Smooth Lerp Animation]
    D --> E[Move Frameless PySide6 Window]
```

### 3. Dual Vision Modes (Blue vs. Red)

VisionDeskAI contains two distinct visual reasoning engines that you can toggle on the fly using `Ctrl + Shift + C`. 

**🔵 Blue Mode (Default)**
* **Input Source**: High-speed internal Desktop Screen Capture (`mss` library).
* **Behavior**: The AI sees what is on your digital monitor. It is optimized for UI navigation, finding buttons, reading code, and guiding your mouse across the operating system.

**🔴 Red Mode (Physical World)**
* **Input Source**: Connected Webcam / Camera (`cv2` OpenCV capture).
* **Behavior**: The AI switches its eyes to your physical webcam. A camera preview window opens on your screen. The AI can now see objects in the real world (e.g., holding up a physical mouse or a piece of hardware) and draw bounding boxes on the live camera feed to guide your physical actions!

**🟢 Local Mode (100% Offline)**
* **Dependencies**: Requires [Ollama](https://ollama.com/) running locally with the `qwen2.5vl:3b` model.
* **Behavior**: Toggle this mode with `Ctrl + Shift + L`. When active, VisionDeskAI runs completely offline without sending any data to Gemini or AssemblyAI. It uses `faster-whisper` for local voice transcription, `qwen2.5vl:3b` for vision/text reasoning, and `pyttsx3` for local text-to-speech. Perfect for privacy-sensitive tasks!
* **Setup**: 
  1. Install Ollama.
  2. Run `ollama pull qwen2.5vl:3b`.
  3. Ensure `OLLAMA_HOST` and `OLLAMA_MODEL` are set in your `.env`.

### 4. 📋 Clipboard Shortcut (Local Mode)

When using **Local Mode**, you can automatically copy the AI's response directly to your system clipboard by simply including the word **"clipboard"** anywhere in your question. This works for both typed text (`Ctrl + Space`) and voice questions (`Ctrl + Q`). 

The response is intelligently formatted as clean text (with Markdown-like lists and without internal coordinates) before being copied.

**Example**:
* **You ask**: *"How do I make a cup of tea? Put the steps in my clipboard."*
* **Result**: The AI explains the steps out loud, shows them on the screen, and automatically places a cleanly formatted numbered list directly into your system clipboard, ready to paste. A brief "✓ Copied to clipboard" toast will appear in the speech bubble to confirm.

### 5. 📺 YouTube Video Suggestions (Local Mode)

When using **Local Mode**, Clicky automatically searches YouTube for top video tutorials or explanations related to your question! 
* It fetches the top two results seamlessly in the background without needing any YouTube API keys.
* The video thumbnails are dynamically downloaded, converted to base64, and rendered as clickable rich-text images right inside the response bubble.
* Clicking the thumbnail or the video title instantly opens the video in your default browser.

### 6. Inline Follow-Up Chat (Multi-Turn Context)

You can ask follow-up questions within the exact same context directly inside the response bubble!
* **Ask Option**: At the very bottom of the response bubble, an **`Ask follow-up...`** button is displayed.
* **Seamless Dark UI**: Clicking the button reveals an inline input field styled identically to the response terminal (Consolas monospace font, dark slate background, and zero distracting blue outlines).
* **Yellow Send Button**: A high-visibility yellow (`#FFFF00`) send button matching the terminal's highlighted keyword styling lets you submit instantly.
* **Context Preservation**: Clicky retains the rolling session history (both User questions and Assistant answers) and passes it directly to Ollama (`qwen2.5vl:3b`) or Gemini, allowing you to ask natural follow-ups without repeating context.
* **Voice Follow-up (Push-to-Talk)**: You can also hold **`Ctrl + Q`** while viewing an answer to speak a follow-up via Push-to-Talk.
* **Smooth Audio Playback (TTS)**: Follow-up responses are read aloud sentence-by-sentence with real-time text-to-speech audio, cleanly interrupting prior speech.
* **Keyboard Friendly**: Press `Enter` to submit, or `Esc` to cancel and return to the bubble view at any time.

---

## 🚀 Installation & Setup

### 1. Prerequisites
- **Python 3.10** or higher
- **Git**
- A working microphone

### 2. Clone & Install
```bash
git clone https://github.com/Jimmy1-arch/VisionDeskAI.git
cd VisionDeskAI

# Set up virtual environment
python -m venv venv

# Activate on Windows:
.\venv\Scripts\activate  

# Activate on macOS/Linux:
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```
> **Note for Windows Users**: PyAudio might require C++ Build Tools. If `pip install pyaudio` fails, you can download the pre-compiled `.whl` from Christoph Gohlke's repository or use `pipwin install pyaudio`.

### 3. API Configuration

VisionDeskAI acts as a client that connects to powerful Cloud APIs. You will need:
1. **AssemblyAI API Key** for voice transcription. ([Get it here](https://www.assemblyai.com/))
2. **Google Gemini API Key** for computer vision. ([Get it here](https://aistudio.google.com/))

Create a `.env` file in the root directory and add your keys:

```env
ASSEMBLYAI_API_KEY=your-assemblyai-key
GEMINI_API_KEY=your-gemini-key
```

### 4. Running the Application
```bash
python main.py
```
*(The desktop widget will appear seamlessly, and you can begin using your hotkeys!)*

### 5. ⌨️ Hotkey Controls (How to Use)
Once the app is running in the background, use these global hotkeys from anywhere on your computer to interact with the assistant:

| Hotkey | Action | Description |
|--------|--------|-------------|
| `Ctrl + Space` | **Text Query** | Opens the input box to type a question manually. |
| `Ctrl + Q` | **Voice Push-To-Talk** | Hold this down, speak your question out loud, and release to send it. |
| `Ctrl + Shift + Space` | **Focus Mode** | Brings the assistant into focus or minimizes it. |
| `Ctrl + Shift + C` | **Toggle Red Mode** | Switches to webcam interaction mode. |
| `Ctrl + Shift + L` | **Toggle Local Mode** | Switches to 100% offline local model execution via Ollama. |
| `Ctrl + Shift + D` | **Draw to Ask** | (Local Mode Only) Draw a freehand loop on your screen to crop an area and ask about it. |
| `Ctrl + H` | **View History** | Opens the interaction history browser window to view past sessions. |
| `Ctrl + /` | **Help Guide** | Opens the help guide window to view hotkeys and modes. |
| `Ctrl + Shift + X` | **Dismiss Bubble** | Immediately dismisses a persistent AI response bubble if one is shown. |
| `Ctrl + Escape` | **Abort Task** | Instantly stops the current AI process or speech and dismisses the bubble. |

---

## 🛠️ Internal Code Structure

If you wish to fork or modify the code, here is a quick breakdown of the module domains:

- `core/`: The nervous system. Contains the `AppController` which manages state transitions, handles asynchronous QThread workers, and interfaces with hardware inputs.
- `ui/`: The visual presentation layer. Entirely custom-drawn PySide6 frameless widgets (`AssistantWidget`, `SpeechBubble`, `HistoryWindow`).
- `database/`: Contains the SQLAlchemy ORM definitions (`models.py`) and repository logic (`service.py`) for local SQLite data persistence.
- `ai/`: Handles external LLM communications, complex multi-step prompting, and safely parsing JSON responses.
- `capture/`: Interfaces with the OS to capture high-speed screenshots using the `mss` library.
- `animation/`: Provides smooth UI kinematics. Contains tracking and math for linear interpolation (Lerp).

To ensure the UI never freezes during heavy network or I/O operations, the app heavily relies on **Model-View-Controller (MVC)**, the **Observer Pattern (Signals & Slots)**, and **QThread Worker Patterns**.

---

## 🤝 Contributing

Contributions, issues and feature requests are welcome!
Feel free to check out the [issues page](https://github.com/Jimmy1-arch/VisionDeskAI/issues). 

**Future Roadmap Ideas:**
- Local LLM Support (e.g. Ollama or LLaVA)
- Screen element caching to reduce API load
- Wake-word detection (VAD) for completely hands-free interaction

## 📜 License

This project is open-sourced under the [MIT License](LICENSE).
