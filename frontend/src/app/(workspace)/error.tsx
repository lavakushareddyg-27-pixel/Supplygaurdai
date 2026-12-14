"use client";

import { CircleAlert } from "lucide-react";
import { EmptyPanel } from "@/components/page-content";

export default function ErrorPage({ reset }: { reset: () => void }) {
  return (
    <>
      <EmptyPanel icon={CircleAlert} title="Workspace could not load" description="Try loading this page again." />
      <button type="button" className="secondary-button mt-4" onClick={reset}>Try again</button>
    </>
  );
}
