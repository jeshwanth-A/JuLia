import { redirect } from "next/navigation";

export default async function ProjectsPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const params = await searchParams;
  const suffix = params.new === "1" ? "&new=1" : "";
  redirect(`/workspace?panel=projects${suffix}`);
}
