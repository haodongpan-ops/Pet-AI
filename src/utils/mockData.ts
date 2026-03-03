export type CellType = 'Neutrophil' | 'Lymphocyte' | 'Monocyte' | 'Reticulocyte';

export interface BoundingBox {
  x: number;
  y: number;
  w: number;
  h: number;
  type: CellType;
  confidence: number;
}

export interface ImageAnalysisResult {
  wbcBoxes: BoundingBox[];
  rbcDensityMap: { x: number; y: number; density: number }[]; // Centers of dense regions
  rbcCount: number;
  wbcCounts: Record<CellType, number>;
  alerts: string[];
}

export function generateMockResult(width: number, height: number): ImageAnalysisResult {
  const wbcCount = Math.floor(Math.random() * 8) + 3; // 3 to 10 WBCs per FOV
  const wbcBoxes: BoundingBox[] = [];
  const wbcCounts: Record<CellType, number> = {
    Neutrophil: 0,
    Lymphocyte: 0,
    Monocyte: 0,
    Reticulocyte: 0,
  };

  const types: CellType[] = ['Neutrophil', 'Lymphocyte', 'Monocyte', 'Reticulocyte'];
  const typeProbabilities = [0.6, 0.25, 0.1, 0.05];

  for (let i = 0; i < wbcCount; i++) {
    const rand = Math.random();
    let type: CellType = 'Neutrophil';
    let cumProb = 0;
    for (let j = 0; j < types.length; j++) {
      cumProb += typeProbabilities[j];
      if (rand <= cumProb) {
        type = types[j];
        break;
      }
    }

    wbcCounts[type]++;

    // Size based on type (20x approx)
    let size = 20;
    if (type === 'Neutrophil') size = Math.random() * 10 + 20;
    if (type === 'Lymphocyte') size = Math.random() * 5 + 15;
    if (type === 'Monocyte') size = Math.random() * 15 + 35;
    if (type === 'Reticulocyte') size = Math.random() * 5 + 10;

    wbcBoxes.push({
      x: Math.random() * (width - size),
      y: Math.random() * (height - size),
      w: size,
      h: size,
      type,
      confidence: 0.85 + Math.random() * 0.14,
    });
  }

  const rbcDensityMap = [];
  const densityCenters = Math.floor(Math.random() * 10) + 5;
  for (let i = 0; i < densityCenters; i++) {
    rbcDensityMap.push({
      x: Math.random() * width,
      y: Math.random() * height,
      density: Math.random() * 0.8 + 0.2, // 0.2 to 1.0
    });
  }

  const rbcCount = Math.floor(Math.random() * 500) + 1500; // 1500-2000 RBCs

  const alerts = [];
  if (wbcCounts.Neutrophil > 6) alerts.push('Neutrophilia detected - possible infection.');
  if (wbcCounts.Monocyte > 2) alerts.push('Monocytosis detected - possible chronic inflammation.');
  if (rbcCount < 1600) alerts.push('Low RBC density - possible anemia.');

  return {
    wbcBoxes,
    rbcDensityMap,
    rbcCount,
    wbcCounts,
    alerts,
  };
}
