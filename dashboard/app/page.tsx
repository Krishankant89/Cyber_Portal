import Link from "next/link";

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-gray-950 text-white">
      <nav className="border-b border-gray-800 px-6 py-4 flex items-center justify-between max-w-6xl mx-auto">
        <div className="flex items-center gap-2">
          <div className="w-8 h-8 bg-blue-600 rounded-lg flex items-center justify-center text-sm font-bold">S</div>
          <span className="font-bold text-lg">SAMARTH-AI</span>
        </div>
        <div className="flex items-center gap-4">
          <Link href="/track" className="text-sm text-gray-400 hover:text-white transition">Track Complaint</Link>
          <Link href="/login" className="text-sm bg-blue-600 hover:bg-blue-700 px-4 py-2 rounded-lg transition">Operator Login</Link>
        </div>
      </nav>

      <section className="max-w-4xl mx-auto px-6 pt-20 pb-16 text-center">
        <div className="inline-flex items-center gap-2 bg-blue-500/10 border border-blue-500/20 text-blue-400 text-xs px-3 py-1.5 rounded-full mb-6">
          <span className="w-1.5 h-1.5 bg-blue-400 rounded-full animate-pulse" />
          AI-Powered Cybercrime Reporting
        </div>
        <h1 className="text-4xl md:text-5xl font-bold leading-tight mb-6">
          Report Cybercrimes in <span className="text-blue-400">60 Seconds</span>
          <br />via WhatsApp
        </h1>
        <p className="text-gray-400 text-lg max-w-2xl mx-auto mb-10">
          Send a voice note or message on WhatsApp. Our AI transcribes your complaint,
          generates a formal FIR, and connects you to the 1930 helpline — all within
          the critical golden hour.
        </p>
        <div className="flex flex-col sm:flex-row gap-4 justify-center">
          <a href="https://wa.me/+911234567890" target="_blank" rel="noopener noreferrer"
            className="bg-green-600 hover:bg-green-700 text-white px-8 py-3.5 rounded-xl font-semibold transition flex items-center justify-center gap-2">
            <span>💬</span> Report via WhatsApp
          </a>
          <Link href="/track" className="bg-gray-800 hover:bg-gray-700 border border-gray-700 text-white px-8 py-3.5 rounded-xl font-semibold transition">
            Track Your Complaint
          </Link>
        </div>
      </section>

      <section className="max-w-5xl mx-auto px-6 py-16 border-t border-gray-800">
        <h2 className="text-2xl font-bold text-center mb-12">How It Works</h2>
        <div className="grid md:grid-cols-4 gap-6">
          {[
            { step: "1", icon: "🎙️", title: "Send Voice Note", desc: "Describe what happened in your own words on WhatsApp — Hindi, English, or Hinglish." },
            { step: "2", icon: "🤖", title: "AI Processes", desc: "Whisper transcribes your voice. GPT-4o converts it into a formal complaint draft." },
            { step: "3", icon: "📋", title: "Complaint Filed", desc: "You receive your Incident ID and formal complaint text instantly on WhatsApp." },
            { step: "4", icon: "🚨", title: "Operator Reviews", desc: "A trained 1930 operator reviews and escalates your case to freeze funds." },
          ].map((item) => (
            <div key={item.step} className="bg-gray-900 border border-gray-800 rounded-xl p-5 text-center">
              <div className="text-3xl mb-3">{item.icon}</div>
              <div className="text-xs text-blue-400 font-semibold mb-1">STEP {item.step}</div>
              <h3 className="font-semibold mb-2">{item.title}</h3>
              <p className="text-gray-400 text-sm">{item.desc}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="max-w-4xl mx-auto px-6 py-16 border-t border-gray-800">
        <div className="grid grid-cols-3 gap-6 text-center">
          {[
            { value: "60s", label: "Average complaint filing time" },
            { value: "1930", label: "National Cybercrime Helpline" },
            { value: "24/7", label: "AI processing availability" },
          ].map((stat) => (
            <div key={stat.label}>
              <div className="text-3xl font-bold text-blue-400 mb-1">{stat.value}</div>
              <div className="text-gray-400 text-sm">{stat.label}</div>
            </div>
          ))}
        </div>
      </section>

      <section className="max-w-5xl mx-auto px-6 py-16 border-t border-gray-800">
        <h2 className="text-2xl font-bold text-center mb-4">Supported Scam Types</h2>
        <p className="text-gray-400 text-center mb-10">Our AI recognises and categorises all major cybercrime types</p>
        <div className="flex flex-wrap justify-center gap-3">
          {["UPI Fraud", "OTP Scam", "Phishing", "Investment Fraud", "Job Fraud", "Sextortion", "KYC Fraud", "Loan App Fraud", "Fake Customer Care"].map((type) => (
            <span key={type} className="bg-gray-900 border border-gray-800 text-gray-300 text-sm px-4 py-2 rounded-full">{type}</span>
          ))}
        </div>
      </section>

      <section className="max-w-3xl mx-auto px-6 py-16 text-center border-t border-gray-800">
        <h2 className="text-2xl font-bold mb-4">Been scammed? Act now.</h2>
        <p className="text-gray-400 mb-8">Every minute counts. The golden hour after a scam is your best chance to freeze funds.</p>
        <a href="tel:1930" className="bg-red-600 hover:bg-red-700 text-white px-8 py-4 rounded-xl font-bold text-lg transition inline-flex items-center gap-2">
          🆘 Call 1930 Now
        </a>
      </section>

      <footer className="border-t border-gray-800 py-8 text-center text-gray-500 text-sm">
        <p>SAMARTH-AI — Built for India&apos;s cybercrime golden hour problem</p>
        <p className="mt-1">
          Powered by OpenAI Whisper + GPT-4o ·{" "}
          <Link href="/login" className="hover:text-gray-300 transition">Operator Portal</Link>
        </p>
      </footer>
    </div>
  );
}
