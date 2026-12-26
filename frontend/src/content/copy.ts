export type SeverityKey = "Major" | "Moderate" | "Minor" | "Unknown";

export const FOOTER_DISCLAIMER =
  "Information only, not medical advice. If a medicine pair is not listed here, that does not mean it is fine. It means we have no information. Please show your medicine list to a doctor or pharmacist.";

export const SEVERITY_LABELS: Record<SeverityKey, string> = {
  Major: "Major",
  Moderate: "Moderate",
  Minor: "Minor",
  Unknown: "Not rated",
};

export const SEVERITY_TEXTS: Record<SeverityKey, string> = {
  Major:
    "DDInter rates this interaction as highly clinically significant and says the two medicines should be strictly avoided together. If you take both, speak to your doctor or pharmacist soon. Do not stop either medicine on your own.",
  Moderate:
    "DDInter says this interaction may make a patient's condition worse and/or mean the treatment needs to change. Ask your doctor or pharmacist whether it matters for you.",
  Minor:
    "DDInter rates this interaction as having minimal clinical significance. Mention it to your pharmacist if you are unsure.",
  Unknown:
    "The database records these two medicines as interacting but has not given a severity rating. Please ask your pharmacist.",
};

export const RECORDED_PAIR_GENERIC_LINE =
  "A recorded interaction means these medicines may affect each other. Do not stop or change any medicine on your own.";

export const DDINTER_ATTRIBUTION =
  "Ratings are from DDInter, assigned by a team of hospital pharmacists. The authors note these severity definitions may not suit every situation worldwide.";

export const STATUS_LABELS = {
  known: "In database",
  hint: "Computer estimate",
  unknown: "Unknown",
} as const;

export const UNKNOWN_PAIR_TEXT =
  "Unknown. We do not have enough information to say anything about this pair.";

export function formatRoughGuessText(pct: number): string {
  return `We have no recorded information about this pair. A computer model made a rough guess: about ${pct} in 100 that it would be a Major interaction. This is only a guess based on patterns in other medicines, and it works less well for newer medicines. It does not mean this combination is fine.`;
}

export function formatPlainWordsLead(majorCount: number, knownCount: number): string {
  if (majorCount > 0) {
    return `${majorCount} combination${majorCount === 1 ? " is" : "s are"} rated Major in the database, which says they should be strictly avoided together. Please speak to your doctor or pharmacist. Do not stop any medicine on your own.`;
  }
  if (knownCount > 0) {
    return `We found ${knownCount} combination${knownCount === 1 ? "" : "s"} with a recorded interaction. It is worth asking your pharmacist about them.`;
  }
  return "None of your combinations are recorded in our database. That does not mean they are fine. It means we have no information.";
}

export function formatNotRecordedCount(count: number): string {
  return `${count} combination${count === 1 ? "" : "s"} ${count === 1 ? "is" : "are"} not in our database.`;
}

export const AUTO_GENERATED_WARNING = "Automatically generated, may be wrong";

export const EVIDENCE_COPY = {
  readFirstTitle: "Read this first",
  readFirstBullets: [
    "This page shows how well the computer estimate did on tests.",
    "Higher bars are better. Pure guessing scores about 0.20 on the serious-pair score.",
    "The model works well for known medicines and much less well for new ones.",
  ],
  reliabilitySubtitle:
    "Comparing the guessed chance against how often pairs were truly rated Major.",
  reliabilityFallbackCaption:
    "This chart compares the guessed chance with how often pairs were truly rated Major.",
  calibrationWorseNote:
    "Calibration did not improve the average error on this test.",
  riskCoverageCaption:
    "The dashed line shows a simple rule that always says the pair is not serious, which is right about 80% of the time because most pairs are not serious.",
} as const;

export const ABOUT_COPY = {
  whatItDoes: [
    "InterCheck looks at the medicines you type in and checks each pair.",
    "If a pair is listed in a pharmacist database, it shows the recorded rating.",
    "If a pair is not listed, it may show a rough computer guess, or it may say Unknown.",
  ],
  ratingsTable: [
    { label: SEVERITY_LABELS.Major, meaning: SEVERITY_TEXTS.Major },
    { label: SEVERITY_LABELS.Moderate, meaning: SEVERITY_TEXTS.Moderate },
    { label: SEVERITY_LABELS.Minor, meaning: SEVERITY_TEXTS.Minor },
    { label: SEVERITY_LABELS.Unknown, meaning: SEVERITY_TEXTS.Unknown },
  ],
  ratingsNote:
    "Ratings come from the DDInter database. For their exact definitions, see the DDInter website.",
  recordedVsNot: [
    {
      heading: "Recorded.",
      body: "The pair is listed in the database. We show the rating that was written down, and you can talk about it with a doctor or pharmacist.",
    },
    {
      heading: "Not in our database.",
      body: "The pair is not listed. That does not mean it is fine. It means we have no recorded information. A computer may still offer a rough guess.",
    },
    {
      heading: "Unknown.",
      body: "We do not have enough information to say anything about the pair. Unknown is not a result that says the pair is fine.",
    },
  ],
  whyRoughGuess:
    "The database only lists interactions that people have already studied. For a pair that is not listed, nobody can say for sure. Our model learns patterns from the pairs that are listed and uses them to make a rough guess, so it can only give a chance and not a fact. It works best for medicines it has learned about and much less well for new ones. When it is not sure enough, it says Unknown instead of guessing.",
  sources: [
    "DDInter is a drug interaction database curated by pharmacists.",
    "An Indian medicine product list, shared under an MIT licence, links brand names to their ingredients.",
    "PubChem is a public source of chemical information used to compare similar medicines.",
  ],
  cannotDo: [
    "The database is incomplete, and some well-known interactions are missing.",
    "29,813 recorded interactions have no rating, so they were not used to teach the model.",
    "Vaccines, insulin and herbal products cannot be analysed by the computer model.",
    "Results are weaker for new medicines.",
    "It cannot tell helpful combinations from harmful ones.",
    "It does not know your age, health conditions or doses.",
    "The severity ratings come from DDInter, and its authors note that pharmacists' judgements are subjective. A rating is not a diagnosis and does not replace advice from your doctor or pharmacist.",
  ],
  technicalDetails: [
    {
      label: "DDInter:",
      text: "160,235 recorded pairs across 1,939 medicines.",
    },
    {
      label: "Indian Medicine Dataset (MIT licence):",
      text: "253,973 Indian brand-name medicines matched to 1,721 active ingredient names.",
    },
    {
      label: "Brand and ingredient matching:",
      text: "Uses salt normalization and fuzzy matching, with user review before checking. Covers 952 of 1,721 Indian ingredient names directly in DDInter (74.13% of product-ingredient mentions).",
    },
    {
      label: "PubChem coverage:",
      text: "Chemical structures were found for 84.83% of DDInter lookup names and 82.45% of Indian ingredient names.",
    },
    {
      label: "",
      text: "Chemical fingerprints and the near-duplicate similarity filter from the original plan were not used. The model uses features derived from the chemical-structure text (SMILES).",
    },
  ],
} as const;

export const PRESCRIPTION_COPY = {
  sectionTitle: "Or upload a prescription photo",
  uploadButton: "Upload prescription photo",
  dropHint: "Drop a JPG or PNG photo here, or use the button above.",
  mobileHint: "On a phone, you can take a clear photo directly.",
  privacyNote:
    "Your photo is only held in memory while we read it. It is not saved in your browser.",
  removePhoto: "Remove photo",
  readingLabel: "Reading your prescription photo...",
  panelTitle: "Medicines we found",
  autoNotice:
    "We read your prescription automatically and may have made mistakes. Please check every medicine name before continuing. Doses and timings are not used.",
  demoBadge: "Demo data",
  readFromImageLabel: "Read from photo:",
  bestMatchLabel: "Closest match:",
  noMatchLabel: "No close match found. Edit the text or skip this line.",
  ingredientsLabel: "Ingredients:",
  alternativesLabel: "Other possible matches",
  selectPrompt: "Use match",
  editButton: "Edit",
  doneEditButton: "Done",
  editPlaceholder: "Type a brand or generic name to search...",
  needsReviewLabel: "Please check this one",
  includeLabel: "Include",
  addSelectedButton: "Add selected medicines",
  noItemsSelected: "Select at least one medicine to add.",
  tryAgainOrType: "try again or type the names yourself",
  confidenceLabels: {
    high: "High",
    medium: "Medium",
    low: "Low",
  },
  errors: {
    no_medicines:
      "We could not find any medicine names in that photo.",
    unreadable:
      "That photo could not be read clearly. Please use a sharper, well-lit image.",
    file_too_large:
      "That file is too large. Please pick a JPG or PNG photo that is 8 MB or smaller.",
    wrong_type:
      "That file type is not supported. Please choose a JPG or PNG photo.",
    server_unavailable:
      "The prescription reader service is not available right now.",
  },
} as const;
