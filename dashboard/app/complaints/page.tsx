"use client";
import { useEffect, useState, useRef } from "react";
import { useRouter } from "next/navigation";
import { formatDistanceToNow } from "date-fns";
import Navbar from "@/components/Navbar";
import StatusBadge from "@/components/StatusBadge";
import type { Complaint } from "@/lib/types";
import { apiFetch, getToken } from "@/lib/api";

const API = process.env.NEXT_PUBLIC_API_URL!;

export default function ComplaintsPage() {
  const router                              = useRouter();
  const [complaints, setComplaints]         = useState<Complaint[]>([]);
  const [loading, setLoading]               = useState(true);
  const [liveCount, setLiveCount]           = useState(0);
  const eventSourceRef                      = useRef<EventSource | null>(null);

  useEffect(() => {
    const token = getToken();
    if (!token) {
      router.push("/login");
      return;
    }

    // Initial fetch
    apiFetch("/complaints/?limit=100")
      .then((data) => {
        setComplaints(data.complaints);
        setLoading(false);
      })
      .catch(() => {
        router.push("/login");
      });

    // SSE connection for real-time updates
    const es = new EventSource(
      `${API}/complaints/stream?token=${token}`
    );

    es.onmessage = (e) => {
      try {
        const data = JSON.parse(e.data);
        if (data.event === "new_complaint") {
          setLiveCount((n) => n + 1);
          // Refresh list when new complaint arrives
          apiFetch("/complaints/?limit=100").then((d) =>
            setComplaints(d.complaints)
          );
        } else if (data.event === "status_update") {
          setComplaints((prev) =>
            prev.map((c) =>
              c.id === data.complaint_id
                ? { ...c, status: data.new_status }
                : c
            )
          );
        }
      } catch {
        // ignore parse errors
      }
    };

    eventSourceRef.current = es;
    return () => es.close();
  }, [router]);

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-950 flex items-center justify-center">
        <p className="text-gray-400">Loading complaints...</p>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-950">
      <Navbar />

      <main className="max-w-5xl mx-auto px-6 py-8">
        {/* Header */}
        <div className="flex items-center justify-between mb-6">
          <div>
            <h1 className="text-xl font-bold text-white">Complaints</h1>
            <p className="text-gray-400 text-sm mt-0.5">
              {complaints.length} total
              {liveCount > 0 && (
                <span className="ml-2 text-green-400">
                  +{liveCount} new this session
                </span>
              )}
            </p>
          </div>
          <span className="flex items-center gap-2 text-sm text-green-400">
            <span className="w-2 h-2 bg-green-400 rounded-full animate-pulse" />
            Live
          </span>
        </div>

        {/* List */}
        {complaints.length === 0 ? (
          <div className="text-center py-20 text-gray-500">
            No complaints yet. Send a WhatsApp message to get started.
          </div>
        ) : (
          <div className="space-y-3">
            {complaints.map((c) => (
              <button
                key={c.id}
                onClick={() => router.push(`/complaints/${c.id}`)}
                className="w-full text-left bg-gray-900 border border-gray-800 rounded-xl p-5 hover:bg-gray-800 hover:border-gray-700 transition"
              >
                <div className="flex items-start justify-between gap-4">
                  <div className="min-w-0">
                    <p className="font-mono text-xs text-gray-500 mb-1">
                      #{c.id.slice(0, 8).toUpperCase()}
                    </p>
                    <p className="font-semibold text-white">
                      {c.crime_category ?? "Uncategorised"}
                    </p>
                    {c.formal_complaint && (
                      <p className="text-gray-400 text-sm mt-1 line-clamp-2">
                        {c.formal_complaint.slice(0, 140)}...
                      </p>
                    )}
                    <p className="text-gray-600 text-xs mt-2">
                      {c.victim_phone} ·{" "}
                      {formatDistanceToNow(new Date(c.created_at))} ago
                    </p>
                  </div>
                  <div className="flex flex-col items-end gap-2 shrink-0">
                    <StatusBadge status={c.status} />
                    {c.suspected_amount && (
                      <span className="text-red-400 font-semibold text-sm">
                        ₹{c.suspected_amount}
                      </span>
                    )}
                  </div>
                </div>
              </button>
            ))}
          </div>
        )}
      </main>
    </div>
  );
}
