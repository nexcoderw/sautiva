import type { Metadata } from "next";
import { OwnerEnrollment } from "@/features/organization/owner-enrollment";

export const metadata: Metadata = {
  title: "Owner invitation · Sautiva",
  robots: { index: false, follow: false },
  referrer: "no-referrer",
};

export default function OwnerInvitationPage() {
  return <OwnerEnrollment />;
}
