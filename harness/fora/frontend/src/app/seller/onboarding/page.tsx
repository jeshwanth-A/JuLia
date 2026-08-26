import { redirect } from "next/navigation";

export default function SellerOnboardingPage() {
  redirect("/settings?section=account");
}
