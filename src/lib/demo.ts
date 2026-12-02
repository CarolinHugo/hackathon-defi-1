import type { ProductionSettings } from "./api";

export function demoProductionSettings(): ProductionSettings {
  return {
    stock_width: 1220,
    stock_height: 2440,
    tool_diameter: 6,
    gap: 8,
    plies: 3,
    bending: "laminated",
    assembly_notes:
      "Exemple de démo : coque lamellée en trois plis, quatre équerres démontables sous la coque, deux par flanc. Positionnement sur gabarit et montage à blanc avant finition.",
    workshop: {
      example: true,
      fasteners:
        "Exemple : quatre équerres intérieures 30 × 30 mm, quatre vis bois Ø3 × 8 mm côté coque et quatre Ø3 × 12 mm côté flanc. Vérifier la tenue sur éprouvette.",
      fastener_positions:
        "Exemple : deux équerres par flanc P04/P05, à 80 mm des extrémités de la ligne d’appui, symétriques gauche/droite. Reporter sur le gabarit F01 après montage à blanc.",
      drilling:
        "Exemple : avant-trous ⌀2 mm, profondeur 5 mm côté coque et 8 mm côté flanc, sur le gabarit F01. ⌀2 mm → contrôle avant vissage. Perçages à réaliser sur éprouvette avant fabrication.",
      mold: "Exemple : moule M01 suivant le profil Y/Z de parameters.json, couples en contreplaqué de 18 mm et peau de protection. Contrôler le rayon et le retour élastique sur trois plis d’essai.",
      adhesive:
        "Exemple : colle de lamellation PVA D3 ; choisir une référence fabricant et vérifier sa fiche technique avant fabrication.",
      clamping:
        "Exemple : cales de protection et serrage progressif du centre vers les bords, points de pression espacés de 80 mm. Pression et durée à confirmer avec la fiche de la colle.",
      cure_hours: 24,
      grain:
        "Exemple : fil longitudinal dans le sens du développé des trois plis, et suivant la hauteur des flancs. Contrôler le sens sur chaque pièce repérée avant découpe.",
    },
  };
}

export function demoCornerInstructions(partId: string): string {
  return `Exemple de démo ${partId} : reprise manuelle des angles au ciseau sur gabarit du contour nominal, ponçage local puis contrôle visuel et mesure avant montage à blanc.`;
}
