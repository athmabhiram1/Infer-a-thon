import "../../components/landing/landing.css";

/* Route-group layout for (landing). Owned by lane/web-landing.
   Brings in landing section styles; theme tokens load from the root layout. */
export default function LandingLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return <>{children}</>;
}
