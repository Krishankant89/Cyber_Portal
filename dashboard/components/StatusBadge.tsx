import type { ComplaintStatus } from "@/lib/types";

const STYLES: Record<ComplaintStatus, string> = {
  RECEIVED:       "bg-blue-500/20 text-blue-300 border-blue-500/30",
  TRANSCRIBING:   "bg-yellow-500/20 text-yellow-300 border-yellow-500/30",
  FORMALISING:    "bg-orange-500/20 text-orange-300 border-orange-500/30",
  PENDING_REVIEW: "bg-purple-500/20 text-purple-300 border-purple-500/30",
  ESCALATED:      "bg-red-500/20 text-red-300 border-red-500/30",
  RESOLVED:       "bg-green-500/20 text-green-300 border-green-500/30",
  REJECTED:       "bg-gray-500/20 text-gray-400 border-gray-500/30",
};

export default function StatusBadge({ status }: { status: ComplaintStatus }) {
  return (
    <span className={`text-xs px-2.5 py-1 rounded-full border font-medium ${STYLES[status] ?? STYLES.RECEIVED}`}>
      {status.replace("_", " ")}
    </span>
  );
}
