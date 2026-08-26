import { redirect } from "next/navigation";

/** Plugins / store surface removed. */
export default function PluginsPage() {
  redirect("/workspace");
}
