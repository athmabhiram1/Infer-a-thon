import Link from "next/link";

const NAV = [
  { href: "#proof", label: "Proof" },
  { href: "#how", label: "How it works" },
  { href: "#lanes", label: "Lanes" },
  { href: "#demo", label: "Demo" },
  { href: "#faq", label: "FAQ" },
];

export default function SiteHeader() {
  return (
    <header className="site-header">
      <div className="wrap site-header-inner">
        <Link href="/" className="brand" aria-label="BatonGate home">
          <span className="brand-mark">
            Baton<span className="gate">Gate</span>
          </span>
          <span className="brand-sub">PR gate · receipts</span>
        </Link>
        <nav className="site-nav" aria-label="Landing sections">
          {NAV.map((item) => (
            <a key={item.href} href={item.href} className="nav-link">
              {item.label}
            </a>
          ))}
          <Link href="/cockpit" className="btn btn-primary">
            Try the live gate
          </Link>
        </nav>
      </div>
    </header>
  );
}
