"use client";
import { useState } from "react";
import Link from "next/link";

const API = process.env.NEXT_PUBLIC_API_URL!;

const STATUS_PROGRESS: Record<string, number> = {
  RECEIVED: 20,
  TRANSCRIBING: 40,
  FORMALISING: 60,
  PENDING_REVIEW: 75,
  ESCALATED: 90,
  RESOLVED: 100,
  REJECTED: 100,
};

const STATUS_COLOR: Record<string, string> = {
  RECEIVED: "text-blue-400",
  TRANSCRIBING: "text-yellow-400",
  FORMALISING: "text-orange-400",
  PENDING_REVIEW: "text-purple-400",
  ESCALATED: "text-red-400",
  RESOLVED: "text-green-400",
  REJECTED: "text-gray-400",
};

interface NextStep {
  id: string;
  title: string;
  description: string;
  action_label: string;
  action_url: string;
  urgent: boolean;
}

interface ComplaintResult {
  incident_id: string;
  status: string;
  status_label: string;
  crime_category: string | null;
  suspected_amount: string | null;
  created_at: string | null;
  next_steps: NextStep[];
  formal_complaint_preview: string | null;
}

export default function TrackPage() {
  const [phone, setPhone] = useState("");
  const [incidentId, setIncidentId] = useState("");
  const [result, setResult] = useState<ComplaintResult | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleLookup(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setResult(null);
    setLoading(true);

    try {
      const res = await fetch(`${API}/complaints/lookup`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          phone: phone.trim(),
          incident_id: incidentId.trim().toUpperCase(),
        }),
      });

      if (!res.ok) {
        const data = await res.json();
        setError(data.detail ?? "Complaint not found. Please check your details.");
        return;
      }

      setResult(await res.json());
    } catch {
      setError("Could not connect to server. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  const progress = result ? (STATUS_PROGRESS[result.status] ?? 0) : 0;

  return (
    <div className="min-h-screen bg-gray-950 text-white">
      <nav className="border-b border-gray-800 px-6 py-4 flex items-center justify-between max-w-4xl mx-auto">
        <Link href="/" className="flex items-center gap-2">
          <div className="w-8 h-8 bg-blue-600 rounded-lg flex items-center justify-center text-sm font-bold">S</div>
          <span className="font-bold">SAMARTH-AI</span>
        </Link>
        <span className="text-gray-400 text-sm">Track Your Complaint</span>
      </nav>

      <main className="max-w-2xl mx-auto px-6 py-12">
        <div className="text-center mb-10">
          <h1 className="text-2xl font-bold mb-2">Track Your Complaint</h1>
          <p className="text-gray-400 text-sm">Enter the details from your WhatsApp confirmation message</p>
        </div>

        <div className="bg-gray-900 border border-gray-800 rounded-xl p-6 mb-6">
          <form onSubmit={handleLookup} className="space-y-4">
            <div>
              <label className="text-sm text-gray-400 block mb-1.5">Your WhatsApp Number</label>
              <input
                type="tel"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                placeholder="e.g. 9876543210"
                required
                className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white placeholder-gray-500 focus:outline-none focus:border-blue-500 text-sm"
              />
              <p className="text-gray-600 text-xs mt-1">The number you used to send the complaint</p>
            </div>
            <div>
              <label className="text-sm text-gray-400 block mb-1.5">Incident ID</label>
              <input
                type="text"
                value={incidentId}
                onChange={(e) => setIncidentId(e.target.value.toUpperCase())}
                placeholder="e.g. A1B2C3D4"
                maxLength={8}
                required
                className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white placeholder-gray-500 focus:outline-none focus:border-blue-500 text-sm font-mono"
              />
              <p className="text-gray-600 text-xs mt-1">8-character ID from your WhatsApp confirmation message</p>
            </div>

            {error && (
              <div className="bg-red-500/10 border border-red-500/30 text-red-400 text-sm rounded-lg px-4 py-3">{error}</div>
            )}

            <button
              type="submit"
              disabled={loading}
              className="w-full bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white py-2.5 rounded-lg font-medium transition text-sm"
            >
              {loading ? "Looking up..." : "Track Complaint"}
            </button>
          </form>
        </div>

        {result && (
          <div className="space-y-4">
            <div className="bg-gray-900 border border-gray-800 rounded-xl p-6">
              <div className="flex items-start justify-between mb-4">
                <div>
                  <p className="text-gray-500 text-xs mb-1">INCIDENT ID</p>
                  <p className="font-mono font-bold text-lg">#{result.incident_id}</p>
                </div>
                <span className={`text-sm font-semibold ${STATUS_COLOR[result.status] ?? "text-gray-400"}`}>
                  {result.status.replace("_", " ")}
                </span>
              </div>

              <div className="mb-3">
                <div className="flex justify-between text-xs text-gray-500 mb-1.5">
                  <span>Progress</span>
                  <span>{progress}%</span>
                </div>
                <div className="h-2 bg-gray-800 rounded-full overflow-hidden">
                  <div
                    className={`h-full rounded-full transition-all duration-500 ${
                      result.status === "RESOLVED" ? "bg-green-500" :
                      result.status === "REJECTED" ? "bg-gray-500" :
                      result.status === "ESCALATED" ? "bg-red-500" : "bg-blue-500"
                    }`}
                    style={{ width: `${progress}%` }}
                  />
                </div>
              </div>

              <p className="text-gray-300 text-sm">{result.status_label}</p>

              <div className="grid grid-cols-2 gap-3 mt-4 text-sm">
                {result.crime_category && (
                  <div>
                    <p className="text-gray-500 text-xs mb-0.5">Category</p>
                    <p className="text-white">{result.crime_category}</p>
                  </div>
                )}
                {result.suspected_amount && (
                  <div>
                    <p className="text-gray-500 text-xs mb-0.5">Amount</p>
                    <p className="text-red-400 font-semibold">₹{result.suspected_amount}</p>
                  </div>
                )}
                {result.created_at && (
                  <div>
                    <p className="text-gray-500 text-xs mb-0.5">Filed On</p>
                    <p className="text-white">
                      {new Date(result.created_at).toLocaleDateString("en-IN", {
                        day: "numeric",
                        month: "short",
                        year: "numeric",
                      })}
                    </p>
                  </div>
                )}
              </div>
            </div>

            {result.next_steps.length > 0 && (
              <div className="bg-gray-900 border border-gray-800 rounded-xl p-6">
                <h2 className="font-semibold mb-4 text-sm text-gray-300">NEXT STEPS</h2>
                <div className="space-y-3">
                  {result.next_steps.map((step) => (
                    <div
                      key={step.id}
                      className={`border rounded-lg p-4 ${
                        step.urgent ? "border-red-500/40 bg-red-500/5" : "border-gray-700 bg-gray-800/50"
                      }`}
                    >
                      <div className="flex items-start justify-between gap-3">
                        <div className="flex-1">
                          <div className="flex items-center gap-2 mb-1">
                            {step.urgent && (
                              <span className="text-xs bg-red-500/20 text-red-400 px-1.5 py-0.5 rounded font-medium">URGENT</span>
                            )}
                            <p className="font-medium text-sm">{step.title}</p>
                          </div>
                          <p className="text-gray-400 text-xs">{step.description}</p>
                        </div>
                        <a
                          href={step.action_url}
                          target={step.action_url.startsWith("tel") ? "_self" : "_blank"}
                          rel="noopener noreferrer"
                          className={`text-xs px-3 py-1.5 rounded-lg font-medium whitespace-nowrap transition ${
                            step.urgent ? "bg-red-600 hover:bg-red-700 text-white" : "bg-gray-700 hover:bg-gray-600 text-white"
                          }`}
                        >
                          {step.action_label}
                        </a>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {result.formal_complaint_preview && (
              <div className="bg-gray-900 border border-gray-800 rounded-xl p-6">
                <h2 className="font-semibold mb-3 text-sm text-gray-300">COMPLAINT DRAFT PREVIEW</h2>
                <p className="text-gray-300 text-sm leading-relaxed">{result.formal_complaint_preview}</p>
                <p className="text-gray-500 text-xs mt-3">Full complaint available to the assigned operator.</p>
              </div>
            )}

            <div className="bg-red-500/10 border border-red-500/30 rounded-xl p-5 text-center">
              <p className="text-sm text-gray-300 mb-3">Need immediate help? Call the National Cybercrime Helpline</p>
              <a href="tel:1930" className="inline-flex items-center gap-2 bg-red-600 hover:bg-red-700 text-white px-6 py-2.5 rounded-lg font-semibold transition text-sm">
                📞 Call 1930
              </a>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
