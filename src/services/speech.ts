let playbackGeneration = 0;

export function isSpeechSupported(): boolean {
  try {
    return (
      typeof window !== 'undefined' &&
      'speechSynthesis' in window &&
      typeof SpeechSynthesisUtterance !== 'undefined'
    );
  } catch {
    return false;
  }
}

export function stopSpeaking(): void {
  playbackGeneration += 1;
  if (!isSpeechSupported()) return;
  try {
    window.speechSynthesis.cancel();
  } catch {
    // Never throw on speechSynthesis failures
  }
}

function pickVoice(language: 'en' | 'hi'): SpeechSynthesisVoice | null {
  try {
    const voices = window.speechSynthesis.getVoices();
    if (!voices || voices.length === 0) return null;
    if (language === 'hi') {
      return (
        voices.find((v) => v.lang.toLowerCase() === 'hi-in') ??
        voices.find((v) => v.lang.toLowerCase().startsWith('hi')) ??
        null
      );
    }
    return (
      voices.find((v) => v.default && v.lang.toLowerCase().startsWith('en')) ??
      voices.find((v) => v.lang.toLowerCase().startsWith('en')) ??
      null
    );
  } catch {
    return null;
  }
}

export function speakTexts(
  texts: string[],
  language: 'en' | 'hi',
  onEnd?: () => void,
): void {
  const generation = ++playbackGeneration;
  if (!isSpeechSupported()) {
    onEnd?.();
    return;
  }

  const queue = texts.map((t) => t.trim()).filter(Boolean);
  if (queue.length === 0) {
    onEnd?.();
    return;
  }

  try {
    window.speechSynthesis.cancel();
    const voice = pickVoice(language);
    let index = 0;
    let finished = false;

    const finish = () => {
      if (generation !== playbackGeneration) return;
      if (!finished) {
        finished = true;
        onEnd?.();
      }
    };

    const speakNext = () => {
      if (generation !== playbackGeneration) return;
      if (index >= queue.length) {
        finish();
        return;
      }
      const utterance = new SpeechSynthesisUtterance(queue[index]);
      utterance.lang = language === 'hi' ? 'hi-IN' : 'en-US';
      if (voice) {
        utterance.voice = voice;
      }
      index += 1;
      utterance.onend = speakNext;
      utterance.onerror = finish;
      window.speechSynthesis.speak(utterance);
    };

    speakNext();
  } catch {
    if (generation === playbackGeneration) onEnd?.();
  }
}
