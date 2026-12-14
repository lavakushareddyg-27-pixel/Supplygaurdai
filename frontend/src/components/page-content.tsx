import { type LucideIcon } from "lucide-react";

export function PageHeading({ title, description }: { title: string; description: string }) {
  return (
    <div className="page-heading">
      <h1>{title}</h1>
      <p>{description}</p>
    </div>
  );
}

export function EmptyPanel({ icon: Icon, title, description }: { icon: LucideIcon; title: string; description: string }) {
  return (
    <section className="surface empty-panel">
      <span className="icon-tile"><Icon size={23} aria-hidden="true" /></span>
      <h2>{title}</h2>
      <p>{description}</p>
    </section>
  );
}
