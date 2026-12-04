// STUB — owned by the fixer lane (final root layout + globals.css live there).
// Minimal stand-in so `npm run build` is green before the merge.
// FIXER: replace this file, and move the tokens import into
// web/app/globals.css as the LAST import:
//   @import "../theme/tokens.css";
import "../theme/tokens.css";

export const metadata = {
  title: "BatonGate",
  description: "PR gate with receipts — SIE senses, Python decides.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
