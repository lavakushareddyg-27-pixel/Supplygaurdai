import Link from "next/link";
import { SearchX } from "lucide-react";
import { EmptyPanel } from "@/components/page-content";

export default function NotFound() {
  return (
    <>
      <EmptyPanel icon={SearchX} title="Page not found" description="Choose a workspace from the navigation or return to the dashboard." />
      <Link href="/" className="secondary-button mt-4">Back to dashboard</Link>
    </>
  );
}
