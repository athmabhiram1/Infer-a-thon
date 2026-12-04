import Link from "next/link";

export default function Home() {
  return (
    <main className="mx-auto flex min-h-screen max-w-2xl flex-col items-start justify-center gap-6 p-8">
      <h1 className="text-3xl font-bold tracking-tight">BatonGate</h1>
      <p className="text-muted-foreground">
        Fail-closed PR risk gate. Live dashboard and evidence verifier.
      </p>
      <nav className="flex gap-4">
        <Link className="underline" href="/cockpit">
          /cockpit
        </Link>
        <Link className="underline" href="/verify">
          /verify
        </Link>
      </nav>
    </main>
  );
}
