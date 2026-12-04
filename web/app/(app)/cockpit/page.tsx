"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import {
  COST_BASELINE_USD,
  GATE_BASE_URL,
  STUB_ROWS,
  fetchRecent,
  p95,
  totalCost,
  type GateRow,
} from "@/lib/gate";

const RERANK_MODEL = "Qwen/Qwen3-Reranker-4B";
const RERANK_CHEAP = "Qwen/Qwen3-Reranker-0.6B";

function VerdictBadge({ verdict, live }: { verdict: string; live: boolean }) {
  if (!live || !verdict) return <Badge className="bg-muted text-muted-foreground">— (offline)</Badge>;
  const color =
    verdict === "GREEN"
      ? "bg-green-600 text-white"
      : verdict === "YELLOW"
        ? "bg-yellow-500 text-black"
        : "bg-red-600 text-white";
  return <Badge className={color}>{verdict}</Badge>;
}

export default function CockpitPage() {
  const [rows, setRows] = useState<GateRow[]>(STUB_ROWS);
  const [live, setLive] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [rerankOn, setRerankOn] = useState(true);
  const [copied, setCopied] = useState(false);

  const refresh = useCallback(async () => {
    const { rows: next, live: ok } = await fetchRecent(GATE_BASE_URL);
    setRows(next);
    setLive(ok);
  }, []);

  useEffect(() => {
    refresh();
    const t = setInterval(refresh, 2000);
    return () => clearInterval(t);
  }, [refresh]);

  const p95Ms = useMemo(() => p95(rows.map((r) => r.latency).filter((n) => n > 0)), [rows]);
  const total = useMemo(() => totalCost(rows), [rows]);
  const selected = useMemo(
    () => rows.find((r) => r.id === selectedId) ?? rows[0] ?? null,
    [rows, selectedId]
  );

  const copyBundle = useCallback(async () => {
    if (!selected) return;
    try {
      await navigator.clipboard.writeText(JSON.stringify(selected, null, 2));
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      setCopied(false);
    }
  }, [selected]);

  return (
    <main className="mx-auto max-w-5xl space-y-6 p-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Cockpit</h1>
          <p className="text-sm text-muted-foreground">Live gate dashboard — BatonGate</p>
        </div>
        <nav className="flex gap-2">
          <Link href="/verify">
            <Button variant="outline" size="sm">Verify evidence</Button>
          </Link>
          <Button variant="secondary" size="sm" onClick={refresh}>
            Refresh now
          </Button>
        </nav>
      </header>

      {/* Readiness strip */}
      <Card>
        <CardContent className="flex flex-wrap items-center gap-3 pt-6">
          <Badge className={live ? "bg-green-600 text-white" : "bg-muted text-muted-foreground"}>
            {live ? "LIVE" : "STUB (backend down)"}
          </Badge>
          <span className="text-sm text-muted-foreground">
            polling <code>GET /v1/_debug/recent</code> every 2s
          </span>
          <span className="text-sm text-muted-foreground">
            base: <code>{GATE_BASE_URL}</code>
          </span>
          {!live && (
            <span className="text-sm text-muted-foreground">
              Showing shape-only stub rows — verdicts are never mocked.
            </span>
          )}
        </CardContent>
      </Card>

      <div className="grid gap-6 md:grid-cols-3">
        {/* p95 ticker */}
        <Card>
          <CardHeader>
            <CardTitle>p95 latency</CardTitle>
            <CardDescription>95th percentile over visible rows</CardDescription>
          </CardHeader>
          <CardContent>
            <p className="text-3xl font-bold">{p95Ms === null ? "—" : `${p95Ms} ms`}</p>
          </CardContent>
        </Card>

        {/* Cost strip */}
        <Card>
          <CardHeader>
            <CardTitle>Cost vs baseline</CardTitle>
            <CardDescription>Baseline ${COST_BASELINE_USD.toFixed(3)}/verdict</CardDescription>
          </CardHeader>
          <CardContent>
            <p className="text-3xl font-bold">
              {total === null ? "—" : `$${total.toFixed(4)}`}
            </p>
            <p className="text-sm text-muted-foreground">
              {total === null ? "no metering reported" : `across ${rows.length} row(s)`}
            </p>
          </CardContent>
        </Card>

        {/* WORM ticker */}
        <Card>
          <CardHeader>
            <CardTitle>WORM ledger</CardTitle>
            <CardDescription>hash-chained audit log</CardDescription>
          </CardHeader>
          <CardContent className="flex items-center gap-2">
            <Badge className="bg-muted text-muted-foreground">
              {live ? "reachable via gate" : "unverified (offline)"}
            </Badge>
            <Link href="/verify">
              <Button size="sm">Verify</Button>
            </Link>
          </CardContent>
        </Card>
      </div>

      {/* Rerank flip panel */}
      <Card>
        <CardHeader>
          <CardTitle>Rerank {rerankOn ? "ON" : "OFF"}</CardTitle>
          <CardDescription>
            Display preview only — no backend toggle endpoint; pinned model {RERANK_MODEL} (cheap alt {RERANK_CHEAP}).
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Button variant="outline" onClick={() => setRerankOn((v) => !v)}>
            Flip to {rerankOn ? "OFF" : "ON"}
          </Button>
        </CardContent>
      </Card>

      {/* Gate table */}
      <Card>
        <CardHeader>
          <CardTitle>Recent gate decisions</CardTitle>
          <CardDescription>id | served_by | guard | $ | latency</CardDescription>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>id</TableHead>
                <TableHead>served_by</TableHead>
                <TableHead>guard</TableHead>
                <TableHead>$</TableHead>
                <TableHead>latency</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((r) => (
                <TableRow
                  key={r.id}
                  className={selected?.id === r.id ? "bg-muted/50" : ""}
                  onClick={() => setSelectedId(r.id)}
                >
                  <TableCell className="font-mono">{r.id || "—"}</TableCell>
                  <TableCell>{r.served_by ?? "—"}</TableCell>
                  <TableCell>
                    <VerdictBadge verdict={r.verdict} live={live} />
                  </TableCell>
                  <TableCell>{typeof r.cost === "number" ? `$${r.cost.toFixed(4)}` : "—"}</TableCell>
                  <TableCell>{r.latency > 0 ? `${r.latency} ms` : "—"}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      {/* Evidence card */}
      <Card>
        <CardHeader>
          <CardTitle>Evidence</CardTitle>
          <CardDescription>
            {selected ? `bundle for ${selected.id}` : "select a row"} — metering only, never verdicts invented
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <pre className="max-h-64 overflow-auto rounded-md bg-muted p-4 text-xs">
            {selected ? JSON.stringify(selected, null, 2) : "—"}
          </pre>
          <Button size="sm" onClick={copyBundle} disabled={!selected}>
            {copied ? "Copied!" : "Copy-bundle"}
          </Button>
        </CardContent>
      </Card>
    </main>
  );
}
