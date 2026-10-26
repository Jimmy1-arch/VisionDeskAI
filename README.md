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
- 💻 **Desktop UI Integration**: A sleek, unobtrusive, transparent UI built on PySide6 that floats seamlessly over your workspace.
- 🗣️ **Ultra-Low Latency TTS with Pre-Warming**: Pipelined audio generation using Microsoft Edge TTS with concurrent connection pre-warming and gapless hardware audio buffering (`pygame.mixer.Channel.queue()`).
- 📱 **Universal QR Share (Cross-Device Clipboard)**: Instant bidirectional text and link transfer between PC and smartphone via dynamic QR codes and real-time streaming listener (`Ctrl + Shift + Q`).
- 🖼️ **Image & Screenshot Paste Support**: Multimodal queries supporting direct clipboard screenshot paste (`Ctrl + V`), right-click context menu, or file drag-and-drop directly into the input bar (`Ctrl + Space`).
- ⚡ **Zero-Latency Capture**: Pre-fetches screenshots the millisecond you stop speaking for lightning-fast AI vision.
- 🖥️ **Multi-Monitor Support**: Automatically detects which monitor your mouse is on and seamlessly scales AI coordinates to that specific screen.
- ⌨️ **Global Hotkeys**: Control the assistant seamlessly via system-wide keyboard hooks, no matter what app you are currently using.
- 🗄️ **Local Database Persistence**: Seamlessly logs all your interactions (text, voice, and camera) to a local SQLite database using SQLAlchemy, with full session tracking.
- 📜 **History Browser UI**: Easily revisit past sessions day-by-day, view AI response times, and pop out full-resolution camera captures directly from the interface.
- 📝 **Structured AI Formatting**: Point-wise, bold-labeled responses with dynamic keyword highlighting and terminal-aesthetic speech bubbles.

---

## 🏗️ System Architecture

VisionDeskAI follows a **Component-Based, Event-Driven Desktop Architecture**. It acts as a thick client connecting to Cloud AI APIs and Local Ollama models while maintaining a fluid 60fps interface.

```mermaid
graph TD
    subgraph Frontend [Desktop UI Layer]
        UI[PySide6 AppController]
        Widget[Floating Assistant Widget]
        Bubble[Speech Bubble Widget]
        InputBox[Image & Text Input Box]
        QRShare[Universal QR Share Window]
        Cam[Camera Preview Widget]
        Hist[History Browser UI]
        UI --- Widget
        UI --- Bubble
        UI --- InputBox
        UI --- QRShare
        UI --- Cam
        UI --- Hist
    end

    subgraph Hardware Layer
        Mic[System Microphone]
        Mouse[Physical Mouse]
        Screen[Desktop Screen]
        Hotkeys[Global Keyboard Hooks]
        Clip[System Clipboard]
        
        Mic -->|Audio Input| PyA[PyAudio]
        Mouse -->|Click Events| Pynput[pynput]
        Screen -->|Pixels| Mss[mss Screen Capture]
        Clip -->|Image/Text| InputBox
    end

    subgraph Core Logic
        VoiceThread[VoiceListener QThread]
        AIThread[AIWorker / LocalWorker QThread]
        TTS[TTSService with Gapless Queue & Pre-Warming]
        DB[DatabaseService SQLAlchemy]
        Storage[Local Image Persistence]
    end

    subgraph AI Backends
        AAI[AssemblyAI / Faster-Whisper STT]
        Gemini[Google Gemini 3.1 Flash Lite]
        Ollama[Local Ollama qwen2.5vl:3b]
        EdgeTTS[Microsoft Edge TTS / pyttsx3]
    end

    PyA --> VoiceThread
    VoiceThread -->|Stream| AAI
    AAI -->|Text| UI
    
    Hotkeys -->|Trigger| UI
    Mss -->|Image| UI
    
    UI -->|Image + Prompt| AIThread
    AIThread -->|Request| Gemini
    AIThread -->|Local Request| Ollama
    Gemini -->|Coordinates + Structured Text| UI
    Ollama -->|Coordinates + Structured Text| UI
    
    UI -->|Text Stream| TTS
    TTS -->|Gapless Audio| EdgeTTS
    
    UI -->|Log Interaction| DB
    UI -->|Save Image| Storage
    DB -.->|Read/Write| Storage
    
    style Frontend fill:#1e1e1e,stroke:#333,stroke-width:2px,color:#fff
    style Hardware Layer fill:#2a2a2a,stroke:#444,stroke-width:2px,color:#fff
    style Core Logic fill:#003366,stroke:#005599,stroke-width:2px,color:#fff
    style AI Backends fill:#336600,stroke:#559900,stroke-width:2px,color:#fff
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

### 7. 📱 Universal QR Share (Cross-Device Clipboard)

Need to quickly move an AI answer to your phone, or send text/links from your phone directly to your PC? VisionDeskAI includes a built-in bidirectional QR Share tool accessible anytime via **`Ctrl + Shift + Q`**:

* **Send to Phone (Mode A)**:
  - If an AI answer was just generated, pressing `Ctrl + Shift + Q` immediately stages that answer and displays a scannable QR code.
  - Scan it with your phone's native camera app to instantly read, copy, or open the link on your mobile browser — **zero mobile apps or installations required**.
* **Receive from Phone (Mode B)**:
  - Switch to the "Receive from Phone" tab to reveal a dynamic QR code connected to an encrypted, randomized push listener.
  - Point your phone camera at the code, type or paste any text or URL on your phone's browser, and hit Submit.
  - The text is pushed in real-time straight into your PC's system clipboard with a subtle desktop confirmation toast!

### 8. 🖼️ Multimodal Screenshot & Image Paste Support

When using the floating query box (**`Ctrl + Space`**), you aren't limited to full-screen captures or text:

* **Paste Anywhere**: Copy any image or screenshot to your clipboard and simply press **`Ctrl + V`** or **`Shift + Insert`** inside the query bar.
* **Full Windows Format Support**: Works out of the box with Windows Snipping Tool (CF_DIB bitmap data), PrintScreen, browser image copy, and local image file drag-and-drop.
* **Right-Click Context Menu**: Right-click the input bar to access **"Paste Screenshot / Image"**.
* **Ask Targeted Questions**: Type a specific question alongside your pasted image (e.g., *"What error is shown here?"* or *"Summarize this diagram"*), or submit immediately to receive an instant concise breakdown.

### 9. ⚡ Ultra-Low Latency TTS with Concurrent Pre-Warming

VisionDeskAI achieves near-instantaneous spoken responses with an advanced speech synthesis architecture:

* **Connection Pre-Warming**: The moment a user submits a prompt, TTSService pre-warms DNS resolution and TLS connections to Microsoft Edge TTS concurrently in the background while the LLM is still reasoning.
* **Smart Sentence Chunking**: Text is split on sentence terminals and protected against false breaks (decimals like `3.14`, abbreviations like `e.g.`, and numbered lists are preserved).
* **Pipelined Producer-Distributor**: Synthesizes upcoming sentences concurrently while the current sentence is playing.
* **Gapless Hardware Queuing**: Preloads audio chunks directly into `pygame.mixer.Channel.queue()` at the hardware audio level, eliminating unnatural gaps, jitter, or stutter between sentences.
* **Speech Cleansing**: Strips markdown formatting, asterisks, bullet marks, and raw LaTeX math symbols before voice synthesis for smooth, natural human speech.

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

VisionDeskAI acts as a client that connects to Cloud AI APIs and supports offline local models.

Create a `.env` file in the root directory:

```env
# Cloud APIs (Required for Cloud Mode)
ASSEMBLYAI_API_KEY="your-assemblyai-key"
GEMINI_API_KEY="your-gemini-key"

# Offline Local Mode Settings (Optional - for Ollama)
OLLAMA_HOST="http://localhost:11434"
OLLAMA_MODEL="qwen2.5vl:3b"

# UI Behavior (Optional)
RESPONSE_BUBBLE_PERSISTENT=true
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
| `Ctrl + Space` | **Text & Image Query** | Opens the floating query bar to type questions, paste screenshots (`Ctrl+V`), or drag-and-drop images. |
| `Ctrl + Q` | **Voice Push-To-Talk** | Hold this down, speak your question out loud, and release to send it. |
| `Ctrl + Shift + Space` | **Focus Mode** | Brings the assistant into focus or minimizes it. |
| `Ctrl + Shift + C` | **Toggle Red Mode** | Switches to physical webcam interaction mode. |
| `Ctrl + Shift + L` | **Toggle Local Mode** | Switches to 100% offline local model execution via Ollama (`qwen2.5vl:3b`). |
| `Ctrl + Shift + D` | **Draw to Ask** | Draw a freehand loop on your screen to isolate an area and ask specifically about it (dimming surrounding context). |
| `Ctrl + Shift + Q` | **Universal QR Share** | Opens the QR Share window to transfer text/links between PC and smartphone clipboard. |
| `Ctrl + H` | **View History** | Opens the interaction history browser window to view past sessions. |
| `Ctrl + /` | **Help Guide** | Opens the help guide window to view hotkeys and modes. |
| `Ctrl + Shift + X` | **Dismiss Bubble** | Immediately dismisses a persistent AI response bubble if one is shown. |
| `Ctrl + Escape` | **Abort Task** | Instantly stops the current AI process or speech and dismisses the bubble. |

---

## 🛠️ Internal Code Structure

If you wish to fork or modify the code, here is a quick breakdown of the module domains:

- `core/`: The nervous system. Contains the `AppController` which manages state transitions, handles asynchronous QThread workers, and interfaces with hardware inputs. Contains `TTSService` with gapless audio queueing and pre-warming.
- `ui/`: The visual presentation layer. Entirely custom-drawn PySide6 frameless widgets (`AssistantWidget`, `SpeechBubble`, `InputBox` with image paste support, `QRShareWindow`, `HistoryWindow`, `HelpWindow`).
- `database/`: Contains the SQLAlchemy ORM definitions (`models.py`) and repository logic (`service.py`) for local SQLite data persistence.
- `ai/`: Handles external LLM communications (Gemini, Ollama), multi-step prompting, structured formatting, and anti-repetition stream cleaners.
- `capture/`: Interfaces with the OS to capture high-speed screenshots using the `mss` library and webcam frames via `opencv-python`.
- `animation/`: Provides smooth UI kinematics. Contains tracking and math for linear interpolation (Lerp).

To ensure the UI never freezes during heavy network or I/O operations, the app heavily relies on **Model-View-Controller (MVC)**, the **Observer Pattern (Signals & Slots)**, and **QThread Worker Patterns**.

---

## 🤝 Contributing

Contributions, issues and feature requests are welcome!
Feel free to check out the [issues page](https://github.com/Jimmy1-arch/VisionDeskAI/issues). 

**Roadmap & Active Milestones:**
- [x] Local LLM & Vision Support (Ollama `qwen2.5vl:3b`)
- [x] Bidirectional Universal QR Share for mobile cross-network clipboard
- [x] Multimodal image & screenshot paste in floating input bar
- [x] Ultra-low latency TTS with concurrent Edge-TTS pre-warming and gapless hardware queue
- [ ] Automated desktop action execution (clicking / typing macros)
- [ ] Screen element caching to reduce redundant API token usage
- [ ] Wake-word detection (VAD) for completely hands-free voice interaction

## 📜 License

This project is open-sourced under the [MIT License](LICENSE).

