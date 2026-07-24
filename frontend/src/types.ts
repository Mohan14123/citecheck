export type Citation = {
  chunk_id: string;
  section_id: string;
  act_id: string;
  section_number?: string;
  section_title?: string;
  quote?: string;
  relevance_score?: number;
  verified?: boolean;
};

export type Message = {
  role: "user" | "assistant";
  content: string;
  citations?: Citation[];
  verified?: boolean;
  confidence?: number;
};
