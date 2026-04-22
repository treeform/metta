import Link from "next/link";

export function ForbiddenPage() {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center px-4 py-16">
      <div className="w-full max-w-lg space-y-6 rounded-3xl border border-softblue-900/10 bg-white/90 p-8 text-center shadow-[0_22px_50px_rgba(14,39,88,0.08)]">
        <div className="space-y-2">
          <h1
            className="text-3xl font-bold text-[#0e2758]"
            style={{ fontFamily: "'Merriweather Sans', sans-serif" }}
          >
            Softmax team access required
          </h1>
          <p className="text-sm text-[#4a5f8c]">
            This page is only available to authenticated Softmax team members.
          </p>
        </div>
        <Link
          href="/"
          className="inline-flex rounded-lg border-2 border-[#0e2758] px-6 py-[0.6rem] text-sm font-semibold tracking-[0.06em] text-[#0e2758] uppercase transition-all duration-150 ease-in-out hover:-translate-y-px hover:shadow-button"
        >
          Back to home
        </Link>
      </div>
    </main>
  );
}

export default ForbiddenPage;
