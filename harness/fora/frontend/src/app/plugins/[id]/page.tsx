import { redirect } from "next/navigation";

/** Plugin detail / store surface removed. */
export default function PluginDetailPage() {
  redirect("/workspace");
}
