// Maps known English option/backend values to i18n message keys.
// Always falls back to the raw value when an unknown string is passed.

export const OPTION_VALUE_TO_KEY: Record<string, string> = {
  // Crops
  Wheat: "options.crop.wheat.label",
  "Rice (Paddy)": "options.crop.rice.label",
  Rice: "options.crop.rice.label",
  Tomato: "options.crop.tomato.label",
  "Maize (Corn)": "options.crop.maize.label",
  Maize: "options.crop.maize.label",
  Cotton: "options.crop.cotton.label",
  Mustard: "options.crop.mustard.label",
  Sugarcane: "options.crop.sugarcane.label",
  Potato: "options.crop.potato.label",

  // Soil types
  Sandy: "options.soil.sandy.label",
  Loamy: "options.soil.loamy.label",
  Clay: "options.soil.clay.label",

  // Water sources
  Borewell: "options.waterSource.borewell.label",
  Canal: "options.waterSource.canal.label",
  Tank: "options.waterSource.tank.label",
  "Tank / Pond": "options.waterSource.tank.label",
  "Rain-fed only": "options.waterSource.rainFed.label",
  "Rain-fed": "options.waterSource.rainFedShort",

  // Irrigation methods
  Drip: "options.irrigation.drip.label",
  Sprinkler: "options.irrigation.sprinkler.label",
  Flood: "options.irrigation.flood.label",

  // Growth stages (FieldRegistrationForm calculateGrowthStage + backend/growth.py)
  "Not sown yet (Planning stage)": "options.growthStage.planning",
  "Scheduled for future sowing": "options.growthStage.future",
  "Initial Stage (Germination & Seedling)": "options.growthStage.initial",
  "Vegetative Stage (Active Foliage)": "options.growthStage.vegetativeStage",
  "Mid-Season / Flowering Stage": "options.growthStage.midSeason",
  "Not sown yet": "options.growthStage.notSownYet",
  Germination: "options.growthStage.germination",
  Vegetative: "options.growthStage.vegetative",
  Flowering: "options.growthStage.flowering",
  Maturity: "options.growthStage.maturity",
};

export function translateOptionValue(
  value: string | null | undefined,
  tRoot: (key: string) => string
): string {
  if (!value) return "";
  if (Object.prototype.hasOwnProperty.call(OPTION_VALUE_TO_KEY, value)) {
    return tRoot(OPTION_VALUE_TO_KEY[value]);
  }
  return value;
}
