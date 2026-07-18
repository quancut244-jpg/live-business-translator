import "./LiveMeetingPage.css";
import ConversationList from "../../components/conversation/ConversationList";
import type { Message } from "../../data/mockMessages";
import {
  ArrowRightLeft,
  Briefcase,
  Check,
  Download,
  Languages,
  MessageCircle,
  Mic,
  MicOff,
  Pause,
  Play,
  Settings,
  Volume2,
  VolumeX,
  X,
  Moon,
  Sun,
  ChevronUp,
  PanelRight,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { ContinuousMicrophone } from "../../services/microphone";
import { LiveTranslationSocket, type LiveSocketEvent } from "../../services/liveSocket";
type SpeakerId = "A" | "B";
const speakers = {
  A: {
    id: "A",
    name: "Speaker A",
    language: "Vietnamese",
    shortLanguage: "VI",
  },
  B: {
    id: "B",
    name: "Speaker B",
    language: "English",
    shortLanguage: "EN",
  },
} as const;
type Theme = "light" | "dark";
type VietnameseAddress = "Anh" | "Chị" | "Ông" | "Bà";
type EnglishAddress = "Mr." | "Ms." | "Sir" | "Madam";
function LiveMeetingPage() {
  const [speakerAAddress, setSpeakerAAddress] =
  useState<VietnameseAddress>("Anh");
  const [speakerBAddress, setSpeakerBAddress] =
  useState<EnglishAddress>("Mr.");
  const [glossaryCategory, setGlossaryCategory] = useState<"Daily Life" | "Business">("Business");
  const [activeSpeakerId, setActiveSpeakerId] = useState<SpeakerId>("A");
  const activeSpeaker = speakers[activeSpeakerId];
  const nextSpeaker = speakers[activeSpeakerId === "A" ? "B" : "A"];
  const [isMuted, setIsMuted] = useState(false);
  const [isPaused, setIsPaused] = useState(false);
  const [isSoundEnabled, setIsSoundEnabled] = useState(true);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);
  const [autoPlayTranslation, setAutoPlayTranslation] = useState(true);
  const [confidenceThreshold, setConfidenceThreshold] = useState(80);
  const [isEndSessionOpen, setIsEndSessionOpen] = useState(false);
  const [isSessionEnded, setIsSessionEnded] = useState(false);
  const [isTaskbarVisible, setIsTaskbarVisible] = useState(true);
  const [isSidebarVisible, setIsSidebarVisible] = useState(true);
  const [messages, setMessages] = useState<Message[]>([]);
  const [connectionStatus, setConnectionStatus] = useState<
    "connecting" | "online" | "offline" | "error"
  >("connecting");
  const [pipelineStage, setPipelineStage] = useState<
    "listening" | "transcribing" | "translating" | "speaking"
  >("listening");
  const socketRef = useRef<LiveTranslationSocket | null>(null);
  const microphoneRef = useRef<ContinuousMicrophone | null>(null);
  const sentChunkCountRef = useRef(0);
  const chunkSpeakerRef = useRef(new Map<number, SpeakerId>());
  const chunkMessageIdRef = useRef(new Map<number, number>());
  const activeSpeakerIdRef = useRef<SpeakerId>("A");
  const [theme, setTheme] = useState<Theme>(() => {return localStorage.getItem("theme") === "dark" ? "dark": "light";});
    useEffect(() => {
      localStorage.setItem("theme", theme);
      document.documentElement.setAttribute("data-theme", theme);
    }, [theme]);
    const handleToggleTheme = () => {
        setTheme((current) =>
    current === "light" ? "dark" : "light"
  );
};
  useEffect(() => {
  if (isPaused || isSessionEnded) {
    return;
  }

  const timerId = window.setInterval(() => {
    setElapsedSeconds((current) => current + 1);
  }, 1000);

  return () => {
    window.clearInterval(timerId);
  };
}, [isPaused, isSessionEnded]);

    const formatSessionTime = (totalSeconds: number) => {
    const hours = Math.floor(totalSeconds / 3600);
    const minutes = Math.floor((totalSeconds % 3600) / 60);
    const seconds = totalSeconds % 60;

    return [hours, minutes, seconds]
      .map((value) => String(value).padStart(2, "0"))
      .join(":");
  };
  useEffect(() => {
    activeSpeakerIdRef.current = activeSpeakerId;
    socketRef.current?.setLanguage(activeSpeakerId === "A" ? "vi" : "en");
  }, [activeSpeakerId]);

  useEffect(() => {
    microphoneRef.current?.setEnabled(
      !isMuted && !isPaused && !isSessionEnded,
    );
  }, [isMuted, isPaused, isSessionEnded]);

  useEffect(() => {
    let cancelled = false;
    const socket = new LiveTranslationSocket();
    const microphone = new ContinuousMicrophone();
    socketRef.current = socket;
    microphoneRef.current = microphone;

    const confidenceFromProbability = (
      probability: number | null | undefined,
    ): Message["confidence"] => {
      if ((probability ?? 0) >= 0.8) return "High";
      if ((probability ?? 0) >= 0.5) return "Medium";
      return "Low";
    };

    const handleSocketEvent = (event: LiveSocketEvent) => {
      if (event.type === "ready") {
        setConnectionStatus("online");
        setPipelineStage("listening");
        return;
      }

      if (event.type === "transcribing") {
        setPipelineStage("transcribing");
        return;
      }

      if (event.type === "translating") {
        setPipelineStage("translating");
        return;
      }

      if (event.type === "speech_complete") {
        setPipelineStage("listening");
        return;
      }

      if (event.type === "no_speech") {
        setPipelineStage("listening");
        return;
      }

      if (event.type === "error") {
        console.error(event.code, event.message);
        setConnectionStatus("error");
        setPipelineStage("listening");
        return;
      }

      if (event.type === "transcript" && event.chunk_number) {
        const speakerId =
          chunkSpeakerRef.current.get(event.chunk_number) ??
          activeSpeakerIdRef.current;
        const speaker = speakers[speakerId];
        const messageId = Date.now() + event.chunk_number;
        chunkMessageIdRef.current.set(event.chunk_number, messageId);

        setMessages((current) => [
          ...current,
          {
            id: messageId,
            speaker: speaker.name,
            language:
              event.detected_language === "en" ? "English" : "Vietnamese",
            originalText: event.text ?? "",
            translatedText: "Translating…",
            confidence: confidenceFromProbability(
              event.language_probability,
            ),
            timestamp: new Date().toLocaleTimeString([], {
              hour: "2-digit",
              minute: "2-digit",
              second: "2-digit",
            }),
          },
        ]);
        setPipelineStage("translating");
        return;
      }

      if (event.type === "translation" && event.chunk_number) {
        const messageId = chunkMessageIdRef.current.get(event.chunk_number);
        if (messageId !== undefined) {
          setMessages((current) =>
            current.map((message) =>
              message.id === messageId
                ? {
                    ...message,
                    translatedText:
                      event.translated_text ?? "Translation unavailable.",
                  }
                : message,
            ),
          );
        }
        setPipelineStage("listening");
      }
    };

    const startLiveSession = async () => {
      try {
        setConnectionStatus("connecting");
        await socket.connect({
          languageHint: "vi",
          audioFormat: "webm",
          speakTranslation: false,
          onEvent: handleSocketEvent,
          onOpen: () => setConnectionStatus("online"),
          onClose: () => {
            if (!cancelled) setConnectionStatus("offline");
          },
          onError: (message) => {
            console.error(message);
            if (!cancelled) setConnectionStatus("error");
          },
        });

        if (cancelled) return;

        await microphone.start(async (audioBlob: Blob) => {
          if (!socket.isOpen()) return;

          sentChunkCountRef.current += 1;
          const expectedChunkNumber = sentChunkCountRef.current;
          const speakerId = activeSpeakerIdRef.current;
          chunkSpeakerRef.current.set(expectedChunkNumber, speakerId);
          socket.setLanguage(speakerId === "A" ? "vi" : "en");
          socket.sendAudio(audioBlob);
          setPipelineStage("transcribing");
        }, 2000);
      } catch (error) {
        console.error(error);
        if (!cancelled) setConnectionStatus("error");
      }
    };

    void startLiveSession();

    return () => {
      cancelled = true;
      microphone.stop();
      socket.close();
      microphoneRef.current = null;
      socketRef.current = null;
    };
  }, []);

const handleSwitchSpeaker = () => {
  setActiveSpeakerId((current) => (current === "A" ? "B" : "A"));
};
const handleEndSession = () => {
  microphoneRef.current?.stop();
  socketRef.current?.close();
  setConnectionStatus("offline");
  setIsSessionEnded(true);
  setIsPaused(true);
  setIsMuted(true);
  setIsEndSessionOpen(false);
};
const handleExportTranscript = () => {
  const transcriptLines = messages.map((message, index) => {
    return [
      `${index + 1}. ${message.speaker}`,
      `Original: ${message.originalText}`,
      `Translation: ${message.translatedText}`,
      "",
    ].join("\n");
  });

  const transcriptContent = [
    "REAL-TIME TRANSLATOR",
    "Vietnamese ↔ English Business Meeting",
    "",
    `Duration: ${formatSessionTime(elapsedSeconds)}`,
    `Status: ${isSessionEnded ? "Ended" : "In progress"}`,
    `Messages: ${messages.length}`,
    "",
    "TRANSCRIPT",
    "----------------------------------------",
    "",
    ...transcriptLines,
  ].join("\n");

  const fileBlob = new Blob([transcriptContent], {
    type: "text/plain;charset=utf-8",
  });

  const downloadUrl = URL.createObjectURL(fileBlob);
  const downloadLink = document.createElement("a");

  downloadLink.href = downloadUrl;
  downloadLink.download = `meeting-transcript-${Date.now()}.txt`;

  document.body.appendChild(downloadLink);
  downloadLink.click();
  document.body.removeChild(downloadLink);

  URL.revokeObjectURL(downloadUrl);
};
  return (
    <div className="live-meeting-page"
            data-theme={theme}>
      <header className="meeting-header meeting-header-glass">
  <div className="meeting-brand">
    <div className="meeting-brand-icon" aria-hidden="true">
      <Languages size={22} />
    </div>

    <div className="meeting-brand-text">
      <strong>Real-Time Translator</strong>
      <span>Vietnamese ↔ English Business Meeting</span>
    </div>
  </div>

  <div className="header-actions">
    <div
  className="connection-status connection-status-compact"
  title={`Translation service is ${connectionStatus}`}
>
  <span className="connection-dot" />
  <span>
    {connectionStatus === "online"
      ? "Online"
      : connectionStatus === "connecting"
        ? "Connecting"
        : connectionStatus === "error"
          ? "Connection error"
          : "Offline"}
  </span>
</div>

    <div
  className={`meeting-timer ${
  isSessionEnded
    ? "meeting-timer-ended"
    : isPaused
      ? "meeting-timer-paused"
      : ""
}`}
>
<span> {isSessionEnded ? "Session ended": isPaused ? "Session paused" : "Session time"}</span>

  <strong>{formatSessionTime(elapsedSeconds)}</strong>
</div>
    <button
  type="button"
  className="header-icon-button"
  aria-label={
    theme === "light"
      ? "Switch to dark theme"
      : "Switch to light theme"
  }
  title={
    theme === "light"
      ? "Dark mode"
      : "Light mode"
  }
  onClick={handleToggleTheme}
>
  {theme === "light" ? (
    <Moon size={19} aria-hidden="true" />
  ) : (
    <Sun size={19} aria-hidden="true" />
  )}
</button>

    <button
      type="button"
      className="header-icon-button"
      aria-label="Open settings"
      title="Settings"
      onClick={() => setIsSettingsOpen(true)}
    >
      <Settings size={19} aria-hidden="true" />
    </button>
  </div>
</header>

      <main className={`meeting-workspace ${
        isSidebarVisible ? "" : "meeting-workspace-collapsed"
      }`}>
        <section className="conversation-section">
          <div className="conversation-header">
            <div>
              <h1>Live Conversation</h1>
              <p>Vietnamese ↔ English</p>
            </div>
          </div>

          <div className="conversation-content">
            <ConversationList messages={messages} />
        </div>
        </section>

        {isSidebarVisible && (
        <aside className="meeting-sidebar">
          <div className="sidebar-panel-header">
            <h2>Meeting Insights</h2>

            <button
              type="button"
              className="sidebar-close-button"
              onClick={() => setIsSidebarVisible(false)}
              aria-label="Hide sidebar"
              title="Hide sidebar"
            >
              <X size={16} aria-hidden="true" />
            </button>
          </div>

          <div className="sidebar-card">
            <div className="sidebar-card-header">
    <h2>Pipeline Status</h2>

    <span
  className={`pipeline-live-badge ${
    isSessionEnded
      ? "pipeline-ended-badge"
      : isPaused
        ? "pipeline-paused-badge"
        : ""
  }`}
>
  <span className="pipeline-live-dot" />

  {isSessionEnded
    ? "Ended"
    : isPaused
      ? "Paused"
      : "Live"}
</span>
  </div>

  <div className="pipeline-list">
    <div className="pipeline-step pipeline-step-complete">
      <div className="pipeline-icon">
        <Check size={16} aria-hidden="true" />
      </div>

      <div className="pipeline-step-content">
        <strong>Listening</strong>
        <span>{pipelineStage === "listening" ? "Microphone active" : "Audio received"}</span>
      </div>
    </div>

    <div className="pipeline-connector pipeline-connector-active" />

    <div className="pipeline-step pipeline-step-active">
      <div className="pipeline-icon">
        <Languages size={17} aria-hidden="true" />
      </div>

      <div className="pipeline-step-content">
        <strong>{pipelineStage === "transcribing" ? "Transcribing" : "Translating"}</strong>
        <span>{pipelineStage === "transcribing" ? "Whisper is processing audio" : "NLLB is processing text"}</span>
      </div>

      <span className="pipeline-loader" aria-label="Processing" />
    </div>

    <div className="pipeline-connector" />

    <div className="pipeline-step pipeline-step-pending">
      <div className="pipeline-icon">
        <Volume2 size={17} aria-hidden="true" />
      </div>

      <div className="pipeline-step-content">
        <strong>Speaking</strong>
        <span>{pipelineStage === "speaking" ? "Playing translation" : "Text output ready"}</span>
      </div>
    </div>
  </div>
          </div>

          <div className="sidebar-card">
  <div className="sidebar-card-header">
    <h2>Turn Indicator</h2>

    <span
      className={`turn-status ${
        isPaused ? "turn-status-paused" : ""
      }`}
    >
      <span className="turn-status-dot" />
      {isPaused ? "Paused" : "Ready"}
    </span>
  </div>

  <div
    className={`turn-speaker-card ${
      activeSpeakerId === "B"
        ? "turn-speaker-card-secondary"
        : ""
    }`}
  >
    <div className="turn-speaker-avatar">
      {activeSpeaker.id}
    </div>

    <div className="turn-speaker-info">
      <span>Current speaker</span>
      <strong>{activeSpeaker.name}</strong>
      <small>{activeSpeaker.language}</small>
    </div>

    <div
      className={`turn-microphone ${
        isMuted ? "turn-microphone-muted" : ""
      }`}
      aria-hidden="true"
    >
      {isMuted ? <MicOff size={18} /> : <Mic size={18} />}
    </div>
  </div>

  <div className="translation-direction">
    <span>{activeSpeaker.shortLanguage}</span>

    <ArrowRightLeft size={15} aria-hidden="true" />

    <span>{nextSpeaker.shortLanguage}</span>
  </div>

  <p className="turn-helper-text">
    {activeSpeaker.name} may begin. {nextSpeaker.name} should wait
    until the turn changes.
  </p>

  <button
    type="button"
    className="switch-speaker-button"
    onClick={handleSwitchSpeaker}
    disabled={isPaused || isSessionEnded}
  >
    <ArrowRightLeft size={16} aria-hidden="true" />
    Switch to {nextSpeaker.name}
  </button>
</div>

          <div className="sidebar-card">
  <div className="sidebar-card-header">
    <h2>Glossary</h2>
  </div>

  <p className="glossary-description">
    Choose a term set to improve translation accuracy for this conversation.
  </p>

  <div
    className="glossary-category-buttons"
    role="group"
    aria-label="Glossary category"
  >
    <button
      type="button"
      className={`glossary-category-button ${
        glossaryCategory === "Daily Life"
          ? "glossary-category-button-active"
          : ""
      }`}
      aria-pressed={glossaryCategory === "Daily Life"}
      onClick={() => setGlossaryCategory("Daily Life")}
    >
      <span className="glossary-category-icon" aria-hidden="true">
        <MessageCircle size={18} />
      </span>
      Daily Life
    </button>

    <button
      type="button"
      className={`glossary-category-button ${
        glossaryCategory === "Business"
          ? "glossary-category-button-active"
          : ""
      }`}
      aria-pressed={glossaryCategory === "Business"}
      onClick={() => setGlossaryCategory("Business")}
    >
      <span className="glossary-category-icon" aria-hidden="true">
        <Briefcase size={18} />
      </span>
      Business
    </button>
  </div>
</div>
        </aside>
        )}

        {!isSidebarVisible && (
          <button
            type="button"
            className="sidebar-reveal-button"
            onClick={() => setIsSidebarVisible(true)}
            aria-label="Show sidebar"
            title="Show sidebar"
          >
            <PanelRight size={17} aria-hidden="true" />
          </button>
        )}
      </main>

      {isTaskbarVisible && (
      <footer className="meeting-controls meeting-controls-glass">
  <div className="meeting-controls-left">
    <span
  className={`controls-live-indicator ${
  isSessionEnded
    ? "controls-ended-indicator"
    : isPaused
      ? "controls-paused-indicator"
      : ""
}`}
>
  <span className="controls-live-dot" />

  {isSessionEnded ? "Meeting ended": isPaused ? "Meeting paused": "Meeting in progress"}
</span>
  </div>

  <div className="meeting-controls-center">
    <button
      type="button"
      className={`control-button ${
        isMuted ? "control-button-danger-active" : ""
      }`}
      aria-pressed={isMuted}
      onClick={() => setIsMuted((current) => !current)}
      disabled={isSessionEnded}
    >
      <span className="control-button-icon">
        {isMuted ? (
          <MicOff size={19} aria-hidden="true" />
        ) : (
          <Mic size={19} aria-hidden="true" />
        )}
      </span>

      <span>{isMuted ? "Unmute" : "Mute"}</span>
    </button>

    <button
      type="button"
      className={`control-button ${
        isPaused ? "control-button-active" : ""
      }`}
      aria-pressed={isPaused}
      onClick={() => setIsPaused((current) => !current)}
      disabled={isSessionEnded}
    >
      <span className="control-button-icon">
        {isPaused ? (
          <Play size={19} aria-hidden="true" />
        ) : (
          <Pause size={19} aria-hidden="true" />
        )}
      </span>

      <span>{isPaused ? "Resume" : "Pause"}</span>
    </button>

    <button
      type="button"
      className={`control-button ${
        !isSoundEnabled ? "control-button-active" : ""
      }`}
      aria-pressed={!isSoundEnabled}
      onClick={() =>
        setIsSoundEnabled((current) => !current)
      }
      disabled={isSessionEnded}
    >
      <span className="control-button-icon">
        {isSoundEnabled ? (
          <Volume2 size={19} aria-hidden="true" />
        ) : (
          <VolumeX size={19} aria-hidden="true" />
        )}
      </span>

      <span>{isSoundEnabled ? "Sound" : "Muted"}</span>
    </button>
  </div>

  <div className="meeting-controls-right">
    <button
      type="button"
      className="export-button"
      onClick={handleExportTranscript}
    >
      <Download size={17} aria-hidden="true" />
      Export
    </button>

    <button
      type="button"
      className="end-button"
      onClick={() => setIsEndSessionOpen(true)}
      disabled={isSessionEnded}
    >
      <X size={17} aria-hidden="true" />
      {isSessionEnded ? "Session Ended" : "End Session"}
    </button>

    <button
      type="button"
      className="taskbar-close-button"
      onClick={() => setIsTaskbarVisible(false)}
      aria-label="Hide toolbar"
      title="Hide toolbar"
    >
      <X size={16} aria-hidden="true" />
    </button>
  </div>
</footer>
      )}

      {!isTaskbarVisible && (
        <button
          type="button"
          className="taskbar-reveal-button"
          onClick={() => setIsTaskbarVisible(true)}
          aria-label="Show toolbar"
          title="Show toolbar"
        >
          <ChevronUp size={17} aria-hidden="true" />
          <span>Controls</span>
        </button>
      )}
{isSettingsOpen && (
  <div
    className="settings-overlay"
    role="presentation"
    onMouseDown={() => setIsSettingsOpen(false)}
  >
    <aside
      className="settings-drawer"
      role="dialog"
      aria-modal="true"
      aria-labelledby="settings-title"
      onMouseDown={(event) => event.stopPropagation()}
    >
      <div className="settings-drawer-header">
        <div>
          <span>Meeting preferences</span>
          <h2 id="settings-title">Settings</h2>
        </div>

        <button
          type="button"
          className="settings-close-button"
          aria-label="Close settings"
          onClick={() => setIsSettingsOpen(false)}
        >
          <X size={19} aria-hidden="true" />
        </button>
      </div>

      <div className="settings-content">
  <section className="settings-section">
    <div className="settings-section-heading">
      <h3>Translation direction</h3>
      <p>Choose the primary meeting languages.</p>
    </div>

    <div className="language-direction-card">
      <div className="language-option">
        <span>Source</span>
        <strong>Vietnamese</strong>
        <small>VI</small>
      </div>

      <ArrowRightLeft size={18} aria-hidden="true" />

      <div className="language-option">
        <span>Target</span>
        <strong>English</strong>    
        <small>EN</small>
      </div>
    </div>
  </section>

  {/* CHÈN SECTION FORMS OF ADDRESS Ở ĐÂY */}
  <section className="settings-section">
    <div className="settings-section-heading">
      <h3>Forms of address</h3>
      <p>
        Choose how each speaker should be addressed in the translation.
      </p>
    </div>

    <div className="address-settings-grid">
      <div className="address-setting">
        <label htmlFor="speaker-a-address">
          Speaker A
        </label>

        <select
          id="speaker-a-address"
          value={speakerAAddress}
          onChange={(event) =>
            setSpeakerAAddress(
              event.target.value as VietnameseAddress
            )
          }
        >
          <option value="Anh">Anh</option>
          <option value="Chị">Chị</option>
          <option value="Ông">Ông</option>
          <option value="Bà">Bà</option>
        </select>

        <small>Vietnamese speaker</small>
      </div>

      <div className="address-setting">
        <label htmlFor="speaker-b-address">
          Speaker B
        </label>

        <select
          id="speaker-b-address"
          value={speakerBAddress}
          onChange={(event) =>
            setSpeakerBAddress(
              event.target.value as EnglishAddress
            )
          }
        >
          <option value="Mr.">Mr.</option>
          <option value="Ms.">Ms.</option>
          <option value="Sir">Sir</option>
          <option value="Madam">Madam</option>
        </select>

        <small>English speaker</small>
      </div>
    </div>
  </section>
        <section className="settings-section">
          <div className="settings-row">
            <div>
              <h3>Auto-play translation</h3>
              <p>Play translated speech automatically.</p>
            </div>

            <button
              type="button"
              className={`settings-toggle ${
                autoPlayTranslation ? "settings-toggle-active" : ""
              }`}
              role="switch"
              aria-checked={autoPlayTranslation}
              onClick={() =>
                setAutoPlayTranslation((current) => !current)
              }
            >
              <span />
            </button>
          </div>
        </section>

        <section className="settings-section">
          <div className="settings-section-heading">
            <div className="settings-range-heading">
              <div>
                <h3>Confidence threshold</h3>
                <p>Flag translations below this confidence level.</p>
              </div>

              <strong>{confidenceThreshold}%</strong>
            </div>
          </div>

          <input
            type="range"
            min="50"
            max="100"
            step="5"
            value={confidenceThreshold}
            className="settings-range"
            aria-label="Confidence threshold"
            onChange={(event) =>
              setConfidenceThreshold(Number(event.target.value))
            }
          />

          <div className="settings-range-labels">
            <span>50%</span>
            <span>100%</span>
          </div>
        </section>

        <section className="settings-section">
          <div className="settings-row">
            <div>
              <h3>Translation audio</h3>
              <p>Enable or disable synthesized speech.</p>
            </div>

            <button
              type="button"
              className={`settings-toggle ${
                isSoundEnabled ? "settings-toggle-active" : ""
              }`}
              role="switch"
              aria-checked={isSoundEnabled}
              onClick={() =>
                setIsSoundEnabled((current) => !current)
              }
            >
              <span />
            </button>
          </div>
        </section>
      </div>

      <div className="settings-drawer-footer">
        <button
          type="button"
          className="settings-done-button"
          onClick={() => setIsSettingsOpen(false)}
        >
          Done
        </button>
      </div>
    </aside>
  </div>
)}
{isEndSessionOpen && (
  <div
    className="end-session-overlay"
    onMouseDown={() => setIsEndSessionOpen(false)}
  >
    <div
      className="end-session-modal"
      role="dialog"
      aria-modal="true"
      onMouseDown={(e) => e.stopPropagation()}
    >
      <div className="end-session-icon">
        <X size={24} />
      </div>

      <h2>End this session?</h2>

      <p>
        The live translation will stop. Your transcript can still be exported.
      </p>

      <div className="end-session-summary">
        <div>
          <span>Duration</span>
          <strong>{formatSessionTime(elapsedSeconds)}</strong>
        </div>

        <div>
          <span>Messages</span>
          <strong>{messages.length}</strong>
        </div>
      </div>

      <div className="end-session-actions">
        <button
          type="button"
          className="end-session-cancel"
          onClick={() => setIsEndSessionOpen(false)}
        >
          Continue meeting
        </button>

        <button
          type="button"
          className="end-session-confirm"
          onClick={handleEndSession}
        >
          End session
        </button>
      </div>
    </div>
  </div>
)}
    </div>
  );
}

export default LiveMeetingPage;