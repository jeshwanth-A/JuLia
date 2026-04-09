import { redirect } from "next/navigation";

export default async function ProjectSettingsPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  redirect(`/workspace?panel=project-hub&projectId=${encodeURIComponent(id)}&projectSettings=1`);
}
