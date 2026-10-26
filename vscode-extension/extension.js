const vscode = require('vscode');
const http = require('http');
const { spawn } = require('child_process');

let activeReview = null;
let codeLensEventEmitter = null;

// Audio voice announcement helper using Windows Speech Synthesizer
function speakVoice(text) {
    try {
        const psCmd = `Add-Type -AssemblyName System.Speech; (New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak('${text.replace(/'/g, "''")}')`;
        const child = spawn('powershell', ['-NoProfile', '-NonInteractive', '-Command', psCmd], { detached: true, stdio: 'ignore' });
        child.unref();
    } catch (e) {
        // Voice is optional
    }
}

// Visual decoration styles for in-editor red and green lines
const deletionDecoration = vscode.window.createTextEditorDecorationType({
    backgroundColor: 'rgba(248, 81, 73, 0.22)',
    isWholeLine: true,
    textDecoration: 'line-through',
    overviewRulerColor: '#f85149',
    overviewRulerLane: vscode.OverviewRulerLane.Right
});

const additionDecoration = vscode.window.createTextEditorDecorationType({
    backgroundColor: 'rgba(46, 160, 67, 0.22)',
    isWholeLine: true,
    overviewRulerColor: '#2ea043',
    overviewRulerLane: vscode.OverviewRulerLane.Right
});

// Clean accidental markdown fences
function cleanCode(raw) {
    let text = raw.trim();
    const fenceMatch = text.match(/^```[a-zA-Z0-9_\-\+\#]*\r?\n([\s\S]*?)\r?\n```$/);
    if (fenceMatch) return fenceMatch[1];
    if (text.startsWith('```')) {
        const lines = text.split(/\r?\n/);
        if (lines.length >= 2 && lines[lines.length - 1].trim().startsWith('```')) {
            return lines.slice(1, -1).join('\n');
        }
    }
    return text;
}

// Query local Ollama instance (qwen2.5-coder:3b)
function queryOllama(codeSnippet) {
    return new Promise((resolve, reject) => {
        const payload = JSON.stringify({
            model: 'qwen2.5-coder:3b',
            prompt: `Fix this code:\n\n${codeSnippet}`,
            system: "You are an expert universal code correction engine. The user provides broken, buggy, or incomplete code. Your task is to fix all syntax errors, logical bugs, and issues. Output ONLY the raw corrected replacement code. Do NOT use markdown code fences. Do NOT include explanations.",
            stream: false,
            options: { temperature: 0.1 }
        });

        const req = http.request({
            hostname: '127.0.0.1',
            port: 11434,
            path: '/api/generate',
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Content-Length': Buffer.byteLength(payload)
            }
        }, (res) => {
            let data = '';
            res.on('data', chunk => { data += chunk; });
            res.on('end', () => {
                try {
                    const parsed = JSON.parse(data);
                    resolve(cleanCode(parsed.response || ''));
                } catch (e) {
                    reject(new Error(`Failed to parse Ollama response: ${e.message}`));
                }
            });
        });

        req.on('error', (err) => {
            reject(new Error(`Ollama connection error: ${err.message}`));
        });

        req.setTimeout(30000, () => {
            req.destroy();
            reject(new Error("Ollama request timed out after 30s"));
        });

        req.write(payload);
        req.end();
    });
}

// Compute diff between original and fixed code lines
function computeDiff(origText, fixedText) {
    const origLines = origText.split(/\r?\n/);
    const fixedLines = fixedText.split(/\r?\n/);

    function norm(s) { return s.replace(/\s+/g, ''); }
    const normOrig = origLines.map(norm);
    const normFixed = fixedLines.map(norm);

    // Simple line matcher: find lines that differ
    let i = 0, j = 0;
    const diffItems = [];

    // Detect comment symbol
    const isJavaOrC = /\b(public|class\s+[A-Z]|import java|void|const|let|var|#include)\b/.test(origText);
    const commentSym = isJavaOrC ? '//' : '#';

    for (let k = 0; k < origLines.length; k++) {
        const origL = origLines[k];
        const fixedL = fixedLines[k] !== undefined ? fixedLines[k] : '';
        if (norm(origL) !== norm(fixedL)) {
            // Line is different / incorrect
            diffItems.push({
                type: 'replace',
                orig: origL,
                fixed: fixedL,
                origIndex: k
            });
        }
    }

    return { origLines, fixedLines, diffItems, commentSym };
}

function activate(context) {
    codeLensEventEmitter = new vscode.EventEmitter();

    // CodeLens Provider to show the [ Accept ] / [ Reject ] button directly above code lines
    const codeLensProvider = {
        onDidChangeCodeLenses: codeLensEventEmitter.event,
        provideCodeLenses(document) {
            if (!activeReview || activeReview.documentUri !== document.uri.toString()) {
                return [];
            }
            const range = new vscode.Range(activeReview.startLine, 0, activeReview.startLine, 0);
            return [
                new vscode.CodeLens(range, {
                    title: "✔ Accept (Alt+Enter)",
                    command: "clickyCoder.acceptFix"
                }),
                new vscode.CodeLens(range, {
                    title: "✖ Reject (Esc)",
                    command: "clickyCoder.rejectFix"
                })
            ];
        }
    };

    context.subscriptions.push(
        vscode.languages.registerCodeLensProvider({ pattern: '**/*' }, codeLensProvider)
    );

    // Command: Fix Code Error (Ctrl + Alt + F)
    const fixCommand = vscode.commands.registerCommand('clickyCoder.fixCode', async () => {
        const editor = vscode.window.activeTextEditor;
        if (!editor) {
            vscode.window.showInformationMessage('No active code editor found.');
            return;
        }

        let targetRange = editor.selection;
        let isFullFile = false;

        if (targetRange.isEmpty) {
            // Select whole file if nothing is highlighted
            const fullRange = new vscode.Range(
                0, 0,
                editor.document.lineCount - 1,
                editor.document.lineAt(editor.document.lineCount - 1).text.length
            );
            targetRange = fullRange;
            isFullFile = true;
        }

        const originalCode = editor.document.getText(targetRange);
        if (!originalCode || !originalCode.trim()) {
            vscode.window.showInformationMessage('Please select code to fix.');
            return;
        }

        speakVoice("Fixing the code");
        const statusItem = vscode.window.setStatusBarMessage('$(sync~spin) Clicky: Fixing code with Qwen Coder...');

        try {
            const fixedCode = await queryOllama(originalCode);
            statusItem.dispose();

            if (!fixedCode || !fixedCode.trim()) {
                vscode.window.showErrorMessage('Ollama returned empty fix.');
                return;
            }

            // Create inline preview:
            // The editor will display the original incorrect lines in red, and the fixed lines in green!
            const origLines = originalCode.split(/\r?\n/);
            const fixedLines = fixedCode.split(/\r?\n/);

            // Build preview text:
            // 1. Incorrect original lines marked
            // 2. Corrected lines
            const isJavaOrC = /\b(public|class\s+[A-Z]|import java|void|const|let|var|#include)\b/.test(originalCode);
            const commentSym = isJavaOrC ? '//' : '#';

            const startLine = targetRange.start.line;
            
            // Build the in-editor preview
            const previewLines = [];
            const redLineRanges = [];
            const greenLineRanges = [];

            // Add original lines (marked as red)
            for (let i = 0; i < origLines.length; i++) {
                previewLines.push(origLines[i]);
            }

            // Add new fixed lines (marked as green)
            for (let j = 0; j < fixedLines.length; j++) {
                previewLines.push(fixedLines[j]);
            }

            const previewText = previewLines.join('\n');

            // Apply preview edit to editor
            await editor.edit(editBuilder => {
                editBuilder.replace(targetRange, previewText);
            });

            // Highlight the red lines (original code lines)
            for (let i = 0; i < origLines.length; i++) {
                const lineNum = startLine + i;
                redLineRanges.push(new vscode.Range(lineNum, 0, lineNum, 0));
            }
            editor.setDecorations(deletionDecoration, redLineRanges);

            // Highlight the green lines (new corrected code lines)
            for (let j = 0; j < fixedLines.length; j++) {
                const lineNum = startLine + origLines.length + j;
                greenLineRanges.push(new vscode.Range(lineNum, 0, lineNum, 0));
            }
            editor.setDecorations(additionDecoration, greenLineRanges);

            // Save active review state
            activeReview = {
                documentUri: editor.document.uri.toString(),
                startLine: startLine,
                origLength: origLines.length,
                fixedLength: fixedLines.length,
                originalCode: originalCode,
                cleanFixedCode: fixedCode,
                previewTotalLines: previewLines.length
            };

            await vscode.commands.executeCommand('setContext', 'clickyCoderHasActiveReview', true);
            codeLensEventEmitter.fire();
            speakVoice("Fix ready. Press Alt Enter to accept.");

        } catch (err) {
            statusItem.dispose();
            vscode.window.showErrorMessage(`Clicky Fix Error: ${err.message}`);
            speakVoice("Could not fix the code");
        }
    });

    // Command: Accept Fix (Alt + Enter or click ✔ Accept)
    const acceptCommand = vscode.commands.registerCommand('clickyCoder.acceptFix', async () => {
        const editor = vscode.window.activeTextEditor;
        if (!editor || !activeReview) return;

        // Clear decorations
        editor.setDecorations(deletionDecoration, []);
        editor.setDecorations(additionDecoration, []);

        // Replace the whole preview block with the pure, clean fixed code
        const startLine = activeReview.startLine;
        const endLine = startLine + activeReview.previewTotalLines - 1;
        const replaceRange = new vscode.Range(
            startLine, 0,
            endLine, editor.document.lineAt(Math.min(endLine, editor.document.lineCount - 1)).text.length
        );

        await editor.edit(editBuilder => {
            editBuilder.replace(replaceRange, activeReview.cleanFixedCode);
        });

        activeReview = null;
        await vscode.commands.executeCommand('setContext', 'clickyCoderHasActiveReview', false);
        codeLensEventEmitter.fire();

        speakVoice("Errors are fixed");
        vscode.window.setStatusBarMessage('✔ Clicky: Fix accepted!', 3000);
    });

    // Command: Reject Fix (Esc or click ✖ Reject)
    const rejectCommand = vscode.commands.registerCommand('clickyCoder.rejectFix', async () => {
        const editor = vscode.window.activeTextEditor;
        if (!editor || !activeReview) return;

        // Clear decorations
        editor.setDecorations(deletionDecoration, []);
        editor.setDecorations(additionDecoration, []);

        // Revert back to original code
        const startLine = activeReview.startLine;
        const endLine = startLine + activeReview.previewTotalLines - 1;
        const replaceRange = new vscode.Range(
            startLine, 0,
            endLine, editor.document.lineAt(Math.min(endLine, editor.document.lineCount - 1)).text.length
        );

        await editor.edit(editBuilder => {
            editBuilder.replace(replaceRange, activeReview.originalCode);
        });

        activeReview = null;
        await vscode.commands.executeCommand('setContext', 'clickyCoderHasActiveReview', false);
        codeLensEventEmitter.fire();

        vscode.window.setStatusBarMessage('✖ Clicky: Fix rejected.', 3000);
    });

    context.subscriptions.push(fixCommand, acceptCommand, rejectCommand);
}

function deactivate() {
    if (activeReview) {
        const editor = vscode.window.activeTextEditor;
        if (editor) {
            editor.setDecorations(deletionDecoration, []);
            editor.setDecorations(additionDecoration, []);
        }
    }
}

module.exports = {
    activate,
    deactivate
};
