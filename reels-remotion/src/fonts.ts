import { loadFont } from "@remotion/fonts";
import { staticFile } from "remotion";

export const fontsReady = Promise.all([
  loadFont({ family: "Anton", url: staticFile("fonts/anton-latin-400-normal.woff2"), weight: "400" }),
  loadFont({ family: "Inter", url: staticFile("fonts/inter-latin-800-normal.woff2"), weight: "800" }),
  loadFont({ family: "Inter", url: staticFile("fonts/inter-latin-900-normal.woff2"), weight: "900" }),
  loadFont({ family: "Kaushan", url: staticFile("fonts/kaushan-script-latin-400-normal.woff2"), weight: "400" }),
]);
