import type { ReactNode } from "react";
import { AuthScreen } from "@/features/auth/auth-screen";

export default function AuthLayout({ children }: { children: ReactNode }) {
  return <AuthScreen>{children}</AuthScreen>;
}
