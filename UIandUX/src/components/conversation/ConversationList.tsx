import type { Message } from "../../data/mockMessages";
import MessageCard from "./MessageCard";

type ConversationListProps = {
  messages: Message[];
};

function ConversationList({ messages }: ConversationListProps) {
  if (messages.length === 0) {
    return (
      <div className="conversation-empty">
        <div className="conversation-empty-icon" aria-hidden="true">
          🎤
        </div>

        <h2>Ready to start</h2>

        <p>
          Start speaking and your live translation will appear here.
        </p>
      </div>
    );
  }

  return (
    <div className="conversation-list">
      {messages.map((message) => (
        <MessageCard
          key={message.id}
          speaker={message.speaker}
          language={message.language}
          originalText={message.originalText}
          translatedText={message.translatedText}
          confidence={message.confidence}
          timestamp={message.timestamp}
        />
      ))}
    </div>
  );
}

export default ConversationList;