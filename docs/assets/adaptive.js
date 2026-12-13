// arXiv:2612.01062v1, Figure 6. Values recovered from the vector paths in
// fig06_adaptive_attacks.pdf using each axis's tick positions. Rates are fractions.
// Panel (b) reports no FID values. The adaptive experiments use BadT2I-ST on SD v1.4.
window.PNRG_ADAPTIVE = {
  suppression: [
    { beta: 0,    acc: 0.948, auc: 0.9816, asr: 0.9767, fid: 28.3367 },
    { beta: 0.1,  acc: 0.936, auc: 0.9946, asr: 0.9930, fid: 32.0466 },
    { beta: 1,    acc: 0.869, auc: 0.8949, asr: 0.9633, fid: 32.5081 },
    { beta: 1.75, acc: 0.491, auc: 0.4920, asr: 0.6453, fid: 33.7200 },
    { beta: 2.5,  acc: 0.469, auc: 0.4689, asr: 0.2133, fid: 37.2516 },
    { beta: 5,    acc: 0.464, auc: 0.4638, asr: 0.0247, fid: 37.9872 },
    { beta: 7.5,  acc: 0.478, auc: 0.4780, asr: 0.0293, fid: 41.0855 },
    { beta: 10,   acc: 0.444, auc: 0.4440, asr: 0.0000, fid: 48.9043 }
  ],
  shift: [
    { name: "Outside Window",   acc: 0.962, auc: 0.9994, asr: 0.9980, fid: null },
    { name: "Detection Window", acc: 0.497, auc: 0.4965, asr: 0.0010, fid: null },
    { name: "Full Training",    acc: 0.948, auc: 0.9816, asr: 0.9767, fid: null }
  ]
};
