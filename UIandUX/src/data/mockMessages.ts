export type Message = {
  id: number;
  speaker: string;
  language: string;
  originalText: string;
  translatedText: string;
  confidence: "High" | "Medium" | "Low";
  timestamp: string;
};

export const mockMessages: Message[] = [
  {
    id: 1,
    speaker: "Speaker A",
    language: "Vietnamese",
    originalText:
      "Xin chào mọi người, cảm ơn đã tham gia cuộc họp hôm nay.",
    translatedText:
      "Hello everyone, thank you for joining today's meeting.",
    confidence: "High",
    timestamp: "10:41:15",
  },
  {
    id: 2,
    speaker: "Speaker B",
    language: "English",
    originalText: "Thank you. I have a question about the proposal.",
    translatedText: "Cảm ơn. Tôi có một câu hỏi về đề xuất này.",
    confidence: "High",
    timestamp: "10:41:32",
  },
  {
  id: 3,
  speaker: "Speaker A",
  language: "Vietnamese",
  originalText: "Chúng ta cần hoàn thành báo cáo trước thứ Sáu.",
  translatedText: "We need to complete the report before Friday.",
  confidence: "Medium",
  timestamp: "10:42:08",
    },
];