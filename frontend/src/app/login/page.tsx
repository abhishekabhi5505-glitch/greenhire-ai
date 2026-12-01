import Link from "next/link";
import { NotBuiltYet } from "@/components/not-built";

export default function Page() {
  return (
    <div className="mx-auto max-w-md px-4 py-24">
      <NotBuiltYet phase={3} what="Registration and login are built with the backend auth in Phase 3." />
      <Link href="/" className="mt-4 inline-block text-sm text-primary">Back to home</Link>
    </div>
  );
}
