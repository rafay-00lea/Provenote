import { useState } from 'react';
import { Mic, MicOff } from 'lucide-react';
import { useSpeechRecognition } from '../hooks/useSpeechRecognition';

export const VOICE_NOTICE_STORAGE_KEY = 'dk_voice_dictation_notice_accepted';

export function VoiceDictationControls({ onFinalTranscript, disabled = false }) {
  const [lang, setLang] = useState('en-US');
  const [noticeAccepted, setNoticeAccepted] = useState(() => {
    try {
      return typeof window !== 'undefined' &&
        window.localStorage?.getItem(VOICE_NOTICE_STORAGE_KEY) === 'true';
    } catch {
      return false;
    }
  });
  const [showNotice, setShowNotice] = useState(false);

  const {
    isSupported,
    isListening,
    interimText,
    error,
    start,
    stop,
  } = useSpeechRecognition({ lang, onFinalTranscript });

  if (!isSupported) {
    return (
      <span
        data-testid="voice-unsupported-hint"
        title="Voice input needs Chrome or Edge"
        className="text-[11px] text-slate-400 px-1.5 py-1 cursor-help"
      >
        Voice input needs Chrome or Edge
      </span>
    );
  }

  const handleMicClick = () => {
    if (disabled) return;
    if (isListening) {
      stop();
      return;
    }
    if (!noticeAccepted) {
      setShowNotice(true);
      return;
    }
    start();
  };

  const handleAcceptNotice = () => {
    try {
      window.localStorage?.setItem(VOICE_NOTICE_STORAGE_KEY, 'true');
    } catch {
      // Ignore storage errors
    }
    setNoticeAccepted(true);
    setShowNotice(false);
    start();
  };

  return (
    <div className="inline-flex flex-col gap-1" data-testid="voice-dictation-controls">
      <div className="inline-flex items-center gap-1">
        <select
          aria-label="Voice language"
          value={lang}
          onChange={(e) => setLang(e.target.value)}
          disabled={isListening || disabled}
          className="px-1.5 py-1 text-xs border border-slate-200 rounded bg-white text-slate-700"
        >
          <option value="en-US">EN (en-US)</option>
          <option value="ur-PK">UR (ur-PK)</option>
        </select>
        <button
          type="button"
          onClick={handleMicClick}
          disabled={disabled}
          aria-label={isListening ? 'Stop dictation' : 'Start dictation'}
          title={isListening ? 'Stop dictation' : 'Start dictation'}
          className={`p-1.5 rounded border transition ${
            isListening
              ? 'bg-rose-50 border-rose-300 text-rose-700'
              : 'border-slate-200 text-slate-600 hover:bg-slate-100'
          }`}
        >
          {isListening ? <MicOff className="w-4 h-4" /> : <Mic className="w-4 h-4" />}
        </button>
      </div>

      {showNotice && (
        <div
          role="dialog"
          aria-label="Voice input privacy notice"
          data-testid="voice-privacy-notice"
          className="p-2.5 rounded-lg border border-amber-300 bg-amber-50 text-amber-900 text-xs space-y-2 max-w-xs"
        >
          <p>
            Voice input uses your browser’s speech service, which may send audio to its provider. Do not dictate restricted content.
          </p>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleAcceptNotice}
              className="px-2.5 py-1 rounded bg-amber-600 hover:bg-amber-700 text-white font-medium"
            >
              Accept
            </button>
            <button
              type="button"
              onClick={() => setShowNotice(false)}
              className="px-2.5 py-1 rounded border border-amber-300 bg-white text-amber-900"
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      {interimText && (
        <div
          dir="auto"
          data-testid="voice-interim-preview"
          className="text-xs text-slate-400 italic px-1"
        >
          {interimText}
        </div>
      )}

      {error && (
        <div
          role="alert"
          data-testid="voice-error-message"
          className="text-xs text-rose-600 px-1"
        >
          {error}
        </div>
      )}
    </div>
  );
}
