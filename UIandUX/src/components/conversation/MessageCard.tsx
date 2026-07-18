import { Copy, Volume2 } from "lucide-react";
type ConfidenceLevel = "High" | "Medium" | "Low";

type MessageCardProps = {
  speaker: string;
  language: string;
  originalText: string;
  translatedText: string;
  confidence: ConfidenceLevel;
  timestamp: string;
};

function MessageCard({
  speaker,
  language,
  originalText,
  translatedText,
  confidence,
  timestamp,
}: MessageCardProps) {
    
  const confidenceClass = confidence.toLowerCase();
  const speakerInitial = speaker.replace("Speaker ", "");
  const speakerClass = speaker === "Speaker A" ? "speaker-a" : "speaker-b";
  

  return (
    <article className="message-card">
      <div className="message-card-header">
        <div className="speaker-info">
    <div
      className={`speaker-avatar ${speakerClass}`}
      aria-hidden="true"
    >
      {speakerInitial}
    </div>

    <div className="speaker-details">
      <strong>{speaker}</strong>
      <span className="language-label">{language}</span>
    </div>
        </div>
        <div className="message-meta">
          <span>{timestamp}</span>

          <span
            className={`confidence-badge confidence-${confidenceClass}`}
          >
            <span className="confidence-dot" aria-hidden="true" />
            {confidence}
          </span>
        </div>
      </div>

      <div className="message-block">
        <span className="message-label">Original</span>
        <p>{originalText}</p>
      </div>

      <div className="message-block translation-block">
        <span className="message-label">Translation</span>
        <p>{translatedText}</p>
      </div>

      <div className="message-actions">
        <button
    type="button"
    className="message-action-button"
    aria-label="Copy translation"
    title="Copy translation"
  >
    <Copy size={17} aria-hidden="true" />
  </button>

  <button
    type="button"
    className="message-action-button"
    aria-label="Replay translation audio"
    title="Replay translation audio"
  >
    <Volume2 size={17} aria-hidden="true" />
  </button>
      </div>
    </article>
  );
  
}


export default MessageCard;