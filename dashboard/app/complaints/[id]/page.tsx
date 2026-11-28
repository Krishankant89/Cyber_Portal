"use client";
import { useEffect, useState, use } from "react";
import { useRouter } from "next/navigation";
import { formatDistanceToNow } from "date-fns";
import Navbar from "@/components/Navbar";
import StatusBadge from "@/components/StatusBadge";
import type { Complaint, ComplaintStatus } from "@/lib/types";
import { apiFetch, getToken } from "@/lib/api";

const ACTIONS: { label: string; status: ComplaintStatus; color: string }[] = [
  { label: "Escalate to 1930", status: "ESCALATED", color: "bg-red-600 hover:bg-red-700" },
  { label: "Mark Resolved",    status: "RESOLVED",  color: "bg-green-600 hover:bg-green-700" },
  { label: "Reject",           status: "REJECTED",  color: "bg-gray-700 hover:bg-gray-600" },
];

export default function ComplaintDetail({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const router = useRouter();
  const [complaint, setComplaint] = useState<Complaint | null>(null);
  const [loading, setLoading] = useState(true);
  const [updating, setUpdating] = useState(false);
  const [note, setNote] = useState("");

  useEffect(() => {
    if (!getToken()) {
      router.push("/login");
      return;
    }
    apiFetch(`/complaints/${id}`)
      .then((data) => {
        setComplaint(data);
        setLoading(false);
      })
      .catch(() => router.push("/complaints"));
  }, [id, router]);

  async function updateStatus(status: ComplaintStatus) {
    if (!complaint) return;
    setUpdating(true);
    try {
      await apiFetch(`/complaints/${complaint.id}/status`, {
        method: "PATCH",
        body: JSON.stringify({ status, note: note || null }),
      });
      setComplaint((prev) => prev ? { ...prev, status } : prev);
      setNote("");
    } catch {
      alert("Failed to update status");
    } finally {
      setUpdating(false);
    }
  }

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-950 flex items-center justify-center">
        <p className="text-gray-400">Loading...</p>
      </div>
    );
  }

  if (!complaint) return null;

  return (
    <div className="min-h-screen bg-gray-950">
      <Navbar />
      <main className="max-w-3xl mx-auto px-6 py-8 space-y-6">
        <button
          onClick={() => router.push("/complaints")}
          className="text-sm text-gray-400 hover:text-white transition"
        >
          ← Back to complaints
        </button>

        {/* Header card */}
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-6">
          <div className="flex items-start justify-between">
            <div>
              <p className="font-mono text-xs text-gray-500 mb-1">
                #{complaint.id.slice(0, 8).toUpperCase()}
              </p>
              <h1 className="text-lg font-bold text-white">
                {complaint.crime_category ?? "Uncategorised"}
              </h1>
              <p className="text-gray-400 text-sm mt-1">
                {formatDistanceToNow(new Date(complaint.created_at))} ago ·{" "}
                {complaint.input_type === "voice" ? "🎙️ Voice" : "💬 Text"}
              </p>
            </div>
            <StatusBadge status={complaint.status} />
          </div>

          <div className="grid grid-cols-2 gap-x-6 gap-y-3 mt-5 text-sm">
            <div>
              <p className="text-gray-500 text-xs mb-0.5">Phone</p>
              <p className="text-white font-mono">{complaint.victim_phone}</p>
            </div>
            <div>
              <p className="text-gray-500 text-xs mb-0.5">Amount</p>
              <p className="text-red-400 font-semibold">
                {complaint.suspected_amount ? `₹${complaint.suspected_amount}` : "N/A"}
              </p>
            </div>
            <div>
              <p className="text-gray-500 text-xs mb-0.5">UPI ID</p>
              <p className="text-white font-mono">{complaint.suspected_upi ?? "N/A"}</p>
            </div>
            <div>
              <p className="text-gray-500 text-xs mb-0.5">Account</p>
              <p className="text-white font-mono">{complaint.suspected_account ?? "N/A"}</p>
            </div>
            {complaint.victim_name && (
              <div>
                <p className="text-gray-500 text-xs mb-0.5">Victim Name</p>
                <p className="text-white">{complaint.victim_name}</p>
              </div>
            )}
          </div>
        </div>

        {/* Raw transcript */}
        {complaint.raw_transcript && (
          <div className="bg-gray-900 border border-gray-800 rounded-xl p-6">
            <div className="flex items-center gap-2 mb-3">
              <h2 className="text-sm font-semibold text-gray-300">
                {complaint.input_type === "voice" ? "🎙️ Voice Transcript (Whisper)" : "💬 Text Input"}
              </h2>
              {complaint.input_type === "voice" && (
                <span className="text-xs bg-purple-500/20 text-purple-400 border border-purple-500/30 px-2 py-0.5 rounded-full">
                  Auto-transcribed
                </span>
              )}
            </div>
            <p className="text-gray-400 text-sm leading-relaxed whitespace-pre-wrap">
              {complaint.raw_transcript}
            </p>
          </div>
        )}

        {/* Formal complaint */}
        {complaint.formal_complaint && (
          <div className="bg-gray-900 border border-gray-800 rounded-xl p-6">
            <h2 className="text-sm font-semibold text-gray-300 mb-3">
              Formal Complaint (GPT-4o Generated)
            </h2>
            <p className="text-white text-sm leading-relaxed whitespace-pre-wrap">
              {complaint.formal_complaint}
            </p>
          </div>
        )}

        {/* Action panel */}
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-6">
          <h2 className="text-sm font-semibold text-gray-300 mb-4">Take Action</h2>
          <textarea
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder="Add a note (optional)..."
            rows={2}
            className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white placeholder-gray-500 focus:outline-none focus:border-blue-500 text-sm mb-4 resize-none"
          />
          <div className="flex gap-3 flex-wrap">
            {ACTIONS.map(({ label, status, color }) => (
              <button
                key={status}
                onClick={() => updateStatus(status)}
                disabled={updating || complaint.status === status}
                className={`px-4 py-2 rounded-lg text-sm font-medium text-white transition ${color} disabled:opacity-40 disabled:cursor-not-allowed`}
              >
                {updating ? "Updating..." : label}
              </button>
            ))}
          </div>
        </div>
      </main>
    </div>
  );
}
