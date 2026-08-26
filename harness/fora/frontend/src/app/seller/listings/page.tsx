import { redirect } from "next/navigation";

export default function SellerListingsPage() {
  redirect("/settings?section=account");
}
