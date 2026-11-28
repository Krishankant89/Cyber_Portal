"use client";
import { useRouter } from "next/navigation";

export default function Navbar() {
  const router = useRouter();

  function logout() {
    localStorage.removeItem("token");
    router.push("/login");
  }

  return (
    <header className="border-b border-gray-800 bg-gray-950 px-6 py-4 flex items-center justify-between">
      <div className="flex items-center gap-3">
        <div className="w-2 h-2 rounded-full bg-green-400 animate-pulse" />
        <span className="font-bold text-white">SAMARTH-AI</span>
        <span className="text-gray-500 text-sm">Operator Dashboard</span>
      </div>
      <div className="flex items-center gap-4">
        <a
          href="/track"
          target="_blank"
          rel="noopener noreferrer"
          className="text-sm text-gray-400 hover:text-white transition"
        >
          Victim Portal ↗
        </a>
        <button
          onClick={logout}
          className="text-sm text-gray-400 hover:text-white transition"
        >
          Sign out
        </button>
      </div>
    </header>
  );
}
