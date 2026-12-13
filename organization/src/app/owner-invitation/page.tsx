import type { Metadata } from "next";
import { AuthScreen } from "@/features/auth/auth-screen";
import { OwnerEnrollment } from "@/features/organization/owner-enrollment";

export const metadata: Metadata = {
  title: "Owner invitation · Sautiva",
  robots: { index: false, follow: false },
  referrer: "no-referrer",
};

export default function OwnerInvitationPage() {
  return (
    <AuthScreen>
      <OwnerEnrollment />
    </AuthScreen>
  );
}
