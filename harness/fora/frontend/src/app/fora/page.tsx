import type { Metadata } from "next";

import { ForaConceptSwitcher } from "./ForaConceptSwitcher";

export const metadata: Metadata = {
  title: "Fora Cultivate Lab",
  description:
    "A switchable prototype for comparing four Fora/Cultivate product directions.",
};

export default function ForaPage() {
  return <ForaConceptSwitcher />;
}
