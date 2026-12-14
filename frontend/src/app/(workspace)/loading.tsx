import { LoaderCircle } from "lucide-react";

export default function Loading() {
  return (
    <div className="surface loading-panel" role="status">
      <LoaderCircle size={19} className="animate-spin" aria-hidden="true" />
      Loading workspace…
    </div>
  );
}
