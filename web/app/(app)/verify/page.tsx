"use client";

import { useState } from "react";
import Link from "next/link";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/textarea";
import { redactSecrets, verifyBundleInput } from "@/lib/verify";

export default function VerifyPage() {
  const [text, setText] = useState("");
  const [result, setResult] = useState<{ pass: boolean; reasons: string[]; kind: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [checking, setChecking] = useState(false);

  async function onVerify() {
    setError(null);
    setResult(null);
    let parsed: unknown;
    try {
      parsed = JSON.parse(text);
    } catch {
      setError("FAIL: input is not valid JSON");
      return;
    }
    setChecking(true);
    try {
      const r = await verifyBundleInput(parsed);
      // Never display secrets: redact secret-looking keys before any render.
      const safe = redactSecrets(r) as { pass: boolean; reasons: string[]; kind: string };
      setResult(safe);
    } finally {
      setChecking(false);
    }
  }

  return (
    <main className="mx-auto max-w-3xl space-y-6 p-6">
      <header className="flex items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Verify evidence</h1>
          <p className="text-sm text-muted-foreground">
            Same semantics as <code>scripts/check_evidence.py</code> — runs fully in your browser.
          </p>
        </div>
        <Link href="/cockpit">
          <Button variant="outline" size="sm">Back to cockpit</Button>
        </Link>
      </header>

      <Card>
        <CardHeader>
          <CardTitle>Paste evidence bundle JSON</CardTitle>
          <CardDescription>
            Decision bundle ($schema batongate/v1) or run evidence (run_id …). Secrets are redacted, never shown.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <Textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder='{"$schema": "batongate/v1", ...} or {"run_id": ..., ...}'
            rows={14}
          />
          <Button onClick={onVerify} disabled={checking || !text.trim()}>
            {checking ? "Checking…" : "Run checks"}
          </Button>
        </CardContent>
      </Card>

      {error && (
        <Card>
          <CardContent className="pt-6">
            <Badge className="bg-red-600 text-white">FAIL</Badge>
            <p className="mt-2 text-sm">{error}</p>
          </CardContent>
        </Card>
      )}

      {result && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Badge className={result.pass ? "bg-green-600 text-white" : "bg-red-600 text-white"}>
                {result.pass ? "PASS" : "FAIL"}
              </Badge>
              <span className="text-sm font-normal text-muted-foreground">{result.kind}</span>
            </CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="list-disc space-y-1 pl-5 text-sm">
              {result.reasons.map((r, i) => (
                <li key={i} className="font-mono text-xs">{r}</li>
              ))}
            </ul>
            <p className="mt-4 text-xs text-muted-foreground">
              Browser limits: parent-link continuity and WORM chain re-hash need filesystem access —
              reported as notes above, never silently passed.
            </p>
          </CardContent>
        </Card>
      )}
    </main>
  );
}
