import localFont from "next/font/local";
import {
  DM_Sans,
  Fira_Code,
  IBM_Plex_Mono,
  Inter,
  JetBrains_Mono,
  Manrope,
  Nunito,
  Outfit,
  Plus_Jakarta_Sans,
  Poppins,
  Roboto,
  Source_Code_Pro,
  Space_Grotesk,
} from "next/font/google";

export const cerebriSans = localFont({
  src: "./fonts/CerebriSans-Book.ttf",
  variable: "--font-cerebri-sans",
  weight: "400",
  display: "swap",
});

export const robotoMono = localFont({
  src: "./fonts/RobotoMono-Variable.ttf",
  variable: "--font-roboto-mono",
  display: "swap",
});

export const sono = localFont({
  src: [
    { path: "./fonts/sono/Sono-ExtraLight.ttf", weight: "200", style: "normal" },
    { path: "./fonts/sono/Sono-Light.ttf", weight: "300", style: "normal" },
    { path: "./fonts/sono/Sono-Regular.ttf", weight: "400", style: "normal" },
    { path: "./fonts/sono/Sono-Medium.ttf", weight: "500", style: "normal" },
    { path: "./fonts/sono/Sono-SemiBold.ttf", weight: "600", style: "normal" },
    { path: "./fonts/sono/Sono-Bold.ttf", weight: "700", style: "normal" },
    { path: "./fonts/sono/Sono-ExtraBold.ttf", weight: "800", style: "normal" },
  ],
  variable: "--font-sono",
  display: "swap",
});

export const inter = Inter({
  variable: "--font-inter",
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  display: "swap",
});

export const roboto = Roboto({
  variable: "--font-roboto",
  subsets: ["latin"],
  weight: ["300", "400", "500", "700"],
  display: "swap",
});

export const outfit = Outfit({
  variable: "--font-outfit",
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  display: "swap",
});

export const manrope = Manrope({
  variable: "--font-manrope",
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  display: "swap",
});

export const poppins = Poppins({
  variable: "--font-poppins",
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  display: "swap",
});

export const dmSans = DM_Sans({
  variable: "--font-dm-sans",
  subsets: ["latin"],
  weight: ["400", "500", "700"],
  display: "swap",
});

export const nunito = Nunito({
  variable: "--font-nunito",
  subsets: ["latin"],
  weight: ["400", "500", "700"],
  display: "swap",
});

export const ibmPlexMono = IBM_Plex_Mono({
  variable: "--font-ibm-plex-mono",
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  display: "swap",
});

export const jetBrainsMono = JetBrains_Mono({
  variable: "--font-jetbrains-mono",
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  display: "swap",
});

export const firaCode = Fira_Code({
  variable: "--font-fira-code",
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  display: "swap",
});

export const plusJakartaSans = Plus_Jakarta_Sans({
  variable: "--font-plus-jakarta-sans",
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  display: "swap",
});

export const spaceGrotesk = Space_Grotesk({
  variable: "--font-space-grotesk",
  subsets: ["latin"],
  weight: ["400", "500", "700"],
  display: "swap",
});

export const sourceCodePro = Source_Code_Pro({
  variable: "--font-source-code-pro",
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  display: "swap",
});

export const workspaceFontVariables = [
  cerebriSans.variable,
  sono.variable,
  robotoMono.variable,
  inter.variable,
  roboto.variable,
  outfit.variable,
  manrope.variable,
  poppins.variable,
  dmSans.variable,
  nunito.variable,
  ibmPlexMono.variable,
  jetBrainsMono.variable,
  firaCode.variable,
  plusJakartaSans.variable,
  spaceGrotesk.variable,
  sourceCodePro.variable,
].join(" ");
