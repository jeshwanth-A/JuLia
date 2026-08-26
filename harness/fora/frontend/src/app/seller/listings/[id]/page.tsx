import { redirect } from "next/navigation";

export default function SellerListingDetailPage() {
  redirect("/settings?section=account");
}
