# VisionDeskAI Developer & Architecture Guide

Welcome to the internal workings of VisionDeskAI! This document is intended for developers who want to contribute, fork, or simply understand how a real-time, screen-aware AI desktop agent is built.

## 🏗️ System Architecture

VisionDeskAI follows a **Component-Based, Event-Driven Desktop Architecture**. 
It acts as a thick client connecting to Cloud AI APIs (Google Gemini, AssemblyAI) while maintaining a fluid 60fps interface.

```mermaid
graph TD
    subgraph Frontend [Desktop UI - PySide6]
        UI[AppController]
        Widget[Floating Desktop Widget]
        Bubble[Speech Bubble Widget]
        UI --- Widget
        UI --- Bubble
    end

    subgraph Hardware & Audio
        Mic[Microphone]
        PyA[PyAudio Capture]
        VoiceThread[VoiceListener QThread]
        MouseThread[MouseClickListener QThread]
        
        Mic -->|Raw Audio| PyA
        PyA --> VoiceThread
    end

    subgraph Cloud Services
        AAI[AssemblyAI API - Speech to Text]
        Gemini[Google Gemini API - Vision/LLM]
        EdgeTTS[Microsoft Edge TTS - Audio Output]
    end

    VoiceThread -->|Audio Bytes| AAI
    AAI -->|Text Query| UI
    UI -->|Screenshot + Query| Gemini
    Gemini -->|JSON Coordinates| UI
    UI -->|Text Response| EdgeTTS
    
    style Frontend fill:#1e1e1e,stroke:#333,stroke-width:2px,color:#fff
    style Hardware & Audio fill:#003366,stroke:#005599,stroke-width:2px,color:#fff
    style Cloud Services fill:#336600,stroke:#559900,stroke-width:2px,color:#fff
```

## 🧩 Core Components

The codebase is heavily modularized into distinct domains:

- `core/`: The nervous system. Contains the `AppController` which manages state transitions, handles asynchronous QThread workers, and interfaces with hardware inputs.
- `ui/`: The visual presentation layer. Entirely custom-drawn PySide6 frameless widgets (`AssistantWidget`, `SpeechBubble`).
- `ai/`: Handles external LLM communications, complex multi-step prompting, and safely parsing JSON responses.
- `capture/`: Interfaces with the OS to capture high-speed screenshots using the `mss` library.
- `animation/`: Provides smooth UI kinematics. Contains tracking and math for linear interpolation (Lerp).

## ⚡ Design Patterns & Concurrency

To ensure the UI never freezes during heavy network or I/O operations, the app heavily relies on:
1. **Model-View-Controller (MVC)**: Segregated UI widgets (View) from `AppController` (Controller) and AI Logic (Model).
2. **Observer Pattern (Signals & Slots)**: Ubiquitous across the Qt app. UI reacts to state changes emitted by background threads without direct coupling.
3. **Worker Thread Pattern**: Blocking operations (network calls, microphone listening, waiting for physical mouse clicks) are offloaded to `QThread` classes (`AIWorker`, `VoiceListener`, `MouseClickListener`).
4. **State Machine**: The `AppState` enum manages distinct operational modes to prevent concurrent overlaps.

## 🧮 Algorithms & Optimization

### Coordinate Normalization
When Gemini analyzes a screenshot, it returns a bounding box normalized from `0` to `1000`. The `AppController` translates this back into absolute screen coordinates to position the assistant precisely on the user's screen.

### Smooth Interpolation (Lerp)
The floating assistant does not teleport. It uses Linear Interpolation running on a 16ms timer (`QTimer`) to smoothly glide to its target destination.

### Payload Optimization
Screenshots are captured natively in C via `mss`, then resized to 1024x1024 using `Pillow` (BILINEAR) before being sent to Gemini. This massively reduces the payload size and API latency without sacrificing OCR quality.

## 🚀 Future Roadmap & Contributing

If you'd like to contribute, here are areas we are looking to improve:
- **Local LLM Support**: Integrating Ollama or local vision models (like LLaVA) to remove internet dependency.
- **Caching**: Implementing caching for static screen elements to reduce API costs.
- **Multi-Monitor Support**: Expanding coordinate logic to span across multiple virtual displays seamlessly.

Feel free to open an issue or submit a Pull Request!