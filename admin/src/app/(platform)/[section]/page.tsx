import { Suspense } from "react";
import { notFound, redirect } from "next/navigation";
import { platformAccess } from "@/features/platform/access";
import { navigationLinks } from "@/features/platform/navigation-links";
import { EmptyState } from "@/shared/ui/empty-state";
import { LoadingState } from "@/shared/ui/loading-state";
import { PageHeader } from "@/shared/ui/page-header";

// An authentication redirect can prevent this segment from rendering.
export const instant = false;

type SectionParams = Promise<{ section: string }>;

async function Section({ params }: { params: SectionParams }) {
  const access = await platformAccess();
  if (!access.profile) return access.blocked;
  const { section } = await params;
  if (section === "owner-invitations") redirect("/organizations");
  const link = navigationLinks.find(
    ({ href }) => href === `/${section}` && href !== "/security",
  );
  if (!link) notFound();
  return (
    <>
      <PageHeader title={link.label} />
      <EmptyState
        icon={link.icon}
        title="This section is unavailable"
        description="This workspace section will open when its platform service is available."
      />
    </>
  );
}

export default function SectionPage({ params }: { params: SectionParams }) {
  return (
    <Suspense fallback={<LoadingState phase="workspace" />}>
      <Section params={params} />
    </Suspense>
  );
}
