import { redirect } from "next/navigation";

/** Seller console removed. */
export default function SellerPage() {
  redirect("/settings?section=account");
}
