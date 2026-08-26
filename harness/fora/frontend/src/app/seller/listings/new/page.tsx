import { redirect } from "next/navigation";

export default function SellerListingNewPage() {
  redirect("/settings?section=account");
}
