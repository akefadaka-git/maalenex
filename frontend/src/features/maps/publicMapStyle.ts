import { apiServiceUrl, appAssetUrl } from "../../api";

type MapStyleSource = {
  url?: string;
  [key: string]: unknown;
};

export type PublicMapStyle = {
  sources: Record<string, MapStyleSource>;
  [key: string]: unknown;
};

export async function loadPublicMapStyle(signal?: AbortSignal): Promise<PublicMapStyle> {
  const response = await fetch(appAssetUrl("/maps/maalenex-public-style.json"), {
    credentials: "omit",
    cache: "no-store",
    signal,
  });
  if (!response.ok) throw new Error("Public map style is unavailable.");

  const style = await response.json() as PublicMapStyle;
  const sources = Object.fromEntries(
    Object.entries(style.sources).map(([name, source]) => {
      if (!source.url?.startsWith("/martin/")) {
        throw new Error(`Public map source ${name} is outside the Martin service allowlist.`);
      }
      return [name, { ...source, url: apiServiceUrl(source.url) }];
    }),
  );
  return { ...style, sources };
}
