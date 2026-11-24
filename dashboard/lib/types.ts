export type ComplaintStatus =
  | "RECEIVED"
  | "TRANSCRIBING"
  | "FORMALISING"
  | "PENDING_REVIEW"
  | "ESCALATED"
  | "RESOLVED"
  | "REJECTED";

export interface Complaint {
  id: string;
  created_at: string;
  updated_at: string;
  victim_phone: string;
  victim_name: string | null;
  raw_transcript: string | null;
  audio_r2_key: string | null;
  input_type: string;
  formal_complaint: string | null;
  suspected_amount: string | null;
  suspected_account: string | null;
  suspected_upi: string | null;
  crime_category: string | null;
  status: ComplaintStatus;
  assigned_operator_id: string | null;
}

export interface Operator {
  id: string;
  email: string;
  full_name: string;
  is_admin: boolean;
}
