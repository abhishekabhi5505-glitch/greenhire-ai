import { PageHeader } from "@/components/page-header";
import { NotBuiltYet } from "@/components/not-built";

export default function Page() {
  return (
    <>
      <PageHeader title="AI Career Assistant" description="Ask questions answered from the real job database, with sources." />
      <NotBuiltYet phase={5} what="The assistant is built with the agent system in Phase 5 and needs an Anthropic API key." />
    </>
  );
}
