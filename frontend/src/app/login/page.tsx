import { Suspense } from "react";
import { AuthForm } from "@/components/auth-form";

export const metadata = { title: "Log in · GreenHire AI" };

export default function Page() {
  return <Suspense><AuthForm mode="login" /></Suspense>;
}
