import { redirect } from "next/navigation";

/** Marketplace admin removed. */
export default function AdminPage() {
  redirect("/workspace");
}
