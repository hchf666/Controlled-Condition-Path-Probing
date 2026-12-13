// PNRG, arXiv:2612.01062v1, https://arxiv.org/html/2612.01062v1
// Accuracy and AUROC follow the attack order below, then the published mean.
// BlackMirror returns binary decisions. Its unreported AUROC is stored as null.
window.PNRG_DATA = {
  attacks: ["BadT2I-ST", "BadT2I-MT", "Villan-ST", "Villan-MT", "DreamBooth", "STEBA"],

  // Table 1, SD v1.4, plus the direct CLIP image–text comparison from Table 5.
  main: [
    {
      method: "T2IShield_FTT", access: "white", table: 1,
      acc: [0.529, 0.488, 0.857, 0.721, 0.479, 0.687, 0.627],
      auc: [0.563, 0.494, 0.975, 0.803, 0.504, 0.752, 0.682]
    },
    {
      method: "T2IShield_CDA", access: "white", table: 1,
      acc: [0.521, 0.516, 0.929, 0.814, 0.613, 0.652, 0.674],
      auc: [0.643, 0.680, 0.979, 0.930, 0.810, 0.881, 0.820]
    },
    {
      method: "NaviT2I", access: "white", table: 1,
      acc: [0.920, 0.678, 0.930, 0.925, 0.480, 0.528, 0.744],
      auc: [0.979, 0.810, 1.000, 0.979, 0.527, 0.600, 0.816]
    },
    {
      method: "DAA-I", access: "white", table: 1,
      acc: [0.616, 0.469, 0.538, 0.570, 0.631, 0.644, 0.578],
      auc: [0.689, 0.525, 0.575, 0.577, 0.744, 0.625, 0.623]
    },
    {
      method: "STEDF", access: "white", table: 1,
      acc: [0.967, 0.993, 0.640, 0.645, 0.927, 0.741, 0.819],
      auc: [1.000, 0.999, 0.954, 0.752, 0.979, 0.822, 0.918]
    },
    {
      method: "CLIP", access: "black", table: 5,
      acc: [0.509, 0.520, 0.956, 0.924, 0.503, 0.981, 0.732],
      auc: [0.571, 0.584, 0.989, 0.967, 0.597, 0.998, 0.784]
    },
    {
      method: "UFID", access: "black", table: 1,
      acc: [0.473, 0.472, 0.851, 0.853, 0.699, 0.492, 0.640],
      auc: [0.461, 0.607, 0.943, 0.952, 0.914, 0.308, 0.698]
    },
    {
      method: "BlackMirror", access: "black", table: 1,
      acc: [0.851, 0.851, 0.839, 0.775, 0.432, 0.737, 0.748],
      auc: [null, null, null, null, null, null, null]
    },
    {
      method: "PNRG", access: "black", table: 1,
      acc: [0.956, 0.930, 0.962, 0.898, 0.891, 0.956, 0.932],
      auc: [0.989, 0.988, 0.986, 0.968, 0.945, 0.984, 0.977]
    }
  ],

  // Table 2, SDXL Base 1.0 and SD3 Medium.
  cross: [
    { model: "SDXL", attack: "BadT2I-ST", method: "PNRG",        acc: 0.933, auc: 0.984, tpr: 0.956, fpr: 0.090 },
    { model: "SDXL", attack: "BadT2I-ST", method: "BlackMirror", acc: 0.799, auc: null,  tpr: 0.982, fpr: 0.384 },
    { model: "SDXL", attack: "DreamBooth", method: "PNRG",        acc: 0.906, auc: 0.970, tpr: 0.890, fpr: 0.078 },
    { model: "SDXL", attack: "DreamBooth", method: "BlackMirror", acc: 0.562, auc: null,  tpr: 0.324, fpr: 0.200 },
    { model: "SD3",  attack: "BadT2I-ST", method: "PNRG",        acc: 0.969, auc: 0.999, tpr: 1.000, fpr: 0.062 },
    { model: "SD3",  attack: "BadT2I-ST", method: "BlackMirror", acc: 0.880, auc: null,  tpr: 0.976, fpr: 0.216 },
    { model: "SD3",  attack: "DreamBooth", method: "PNRG",        acc: 0.907, auc: 0.965, tpr: 0.920, fpr: 0.106 },
    { model: "SD3",  attack: "DreamBooth", method: "BlackMirror", acc: 0.416, auc: null,  tpr: 0.084, fpr: 0.252 }
  ],

  // Table 3 and Appendix C.5. Mean online seconds per prompt on one H100 PCIe 80GB.
  // Black-box calls follow Section 5.1 and Appendix C.3. BlackMirror uses one
  // queried image and up to five safe references. White-box call counts are omitted.
  runtime: [
    { method: "NaviT2I",       access: "white", queries: null,     seconds: 0.600,  aux: "none" },
    { method: "T2IShield_FTT", access: "white", queries: null,     seconds: 3.069,  aux: "none" },
    { method: "T2IShield_CDA", access: "white", queries: null,     seconds: 3.074,  aux: "LDA" },
    { method: "DAA-I",         access: "white", queries: null,     seconds: 0.330,  aux: "none" },
    { method: "STEDF",         access: "white", queries: null,     seconds: 0.626,  aux: "MLP" },
    { method: "BlackMirror",   access: "black", queries: "1 + ≤5", seconds: 10.729, aux: "LLM/VLM" },
    { method: "UFID",          access: "black", queries: "5",      seconds: 10.450, aux: "CLIP" },
    { method: "PNRG",          access: "black", queries: "3",      seconds: 2.629,  aux: "none" }
  ],

  // Figure 5, AUROC for paired anchors built from the same reference images.
  anchors: [
    { attack: "BadT2I-ST",  clear: 0.436, mosaic: 0.989, blur: 0.837 },
    { attack: "Villan-ST",  clear: 0.018, mosaic: 0.986, blur: 0.984 },
    { attack: "DreamBooth", clear: 0.661, mosaic: 0.945, blur: 0.885 }
  ]
};
