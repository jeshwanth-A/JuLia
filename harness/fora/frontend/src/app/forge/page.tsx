import { redirect } from "next/navigation";

export const dynamic = "force-dynamic";

export default function ForgeRoutePage() {
  redirect("/workspace?panel=forge");
}
