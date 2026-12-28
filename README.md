# Grover's algorithm: where theory and hardware disagree

A small, fully reproducible study of Grover's search on 3 qubits, run on an
ideal simulator and on a noise model built from IBM calibration data.

**Finding:** the iteration count that is optimal in theory is not the one that
is optimal on hardware, and the gap is large enough to invert the ranking.
Textbook analysis says 6 iterations (P = 0.9999) beats 2 (P = 0.9453). On a
calibrated device noise model, 2 iterations gives 0.74 while 6 gives 0.48 —
worse than a *single* iteration. Depth, not rotation angle, becomes the
binding constraint.

## Results

Search space: 8 states. Target: `|101>`. 8192 shots. Noise model: `fake_sherbrooke`
(127-qubit Eagle calibration snapshot). Random guessing baseline: 0.125.

### Implementation check against theory

| Iterations | Amplitude of target | Measured P | Analytic P |
|---:|---:|---:|---:|
| 0 | 0.3536 | 0.1250 | 0.1250 |
| 1 | -0.8839 | 0.7812 | 0.7813 |
| 2 | 0.9723 | 0.9453 | 0.9453 |
| 3 | -0.5745 | 0.3301 | 0.3301 |
| 4 | -0.1105 | 0.0122 | 0.0122 |
| 5 | 0.7403 | 0.5480 | 0.5480 |
| 6 | -0.9999 | 0.9998 | 0.9998 |

Statevector amplitudes match `sin((2k+1)θ)²` to four decimal places, which
confirms the oracle and diffuser are correct before any noise is introduced.
The non-monotonic behaviour is the expected over-rotation: the state rotates
past the target and back.

### Ideal vs noisy, as depth grows

| Iterations | Ideal P | Noisy P | Retention | Transpiled depth | 2q gates |
|---:|---:|---:|---:|---:|---:|
| 1 | 0.7772 | 0.6910 | 0.889 | 84 | 17 |
| 2 | 0.9415 | 0.7400 | 0.786 | 178 | 37 |
| 3 | 0.3331 | 0.2612 | 0.784 | 272 | 57 |
| 6 | 0.9999 | 0.4760 | 0.476 | 554 | 117 |

![noise vs depth](results/noise_vs_depth.png)

Retention is `noisy P / ideal P` — the fraction of theoretical performance that
survives device noise. The raw difference `ideal - noisy` is reported in
`results.json` but is not the right comparison across iteration counts, because
it is confounded by the ideal probability itself: k=3 shows a small raw
difference only because its ideal probability is already low.

Retention falls monotonically with two-qubit gate count (0.889, 0.786, 0.784,
0.476) while showing no clean relationship to iteration count. Each iteration
adds roughly 20 ECR gates after transpilation, and errors compound
multiplicatively across them.

### On real hardware

Submitted to `ibm_kingston` (156-qubit Heron r2) via Qiskit Runtime, k=2, 4096 shots.

| Run | P(success) | Retention | Transpiled depth | 2q gates |
|---|---:|---:|---:|---:|
| Ideal simulator | 0.9415 | — | 10 | 0 |
| `fake_sherbrooke` model | 0.7400 | 0.786 | 178 | 37 |
| **`ibm_kingston` (hardware)** | **0.8335** | **0.885** | 134 | 37 |

The real device outperformed the noise model by 9 percentage points. Two
contributing factors, both visible in the table:

- **Generation.** `fake_sherbrooke` is a calibration snapshot of a 127-qubit
  Eagle processor; Kingston is Heron r2, with better two-qubit gate fidelity.
  An Eagle-derived noise model is systematically pessimistic for a Heron
  device, so the gap is not calibration drift but a generational difference.
- **Depth.** Both transpilations produced the same 37 two-qubit gates, but
  Kingston's came out at depth 134 against Sherbrooke's 178 — its coupling map
  and tunable couplers allow more gates to run in parallel. Less idle time
  means less decoherence for the same gate count.

The practical implication: picking a `fake_*` backend is a modelling decision,
not a detail. Matching the generation of the intended target matters.

### Error structure

Wrong outcomes are not uniformly distributed. Grouping the 682 incorrect shots
by Hamming distance from the target `101`:

| Distance from target | Outcomes | Mean count |
|---:|---|---:|
| 1 | `001`=150, `111`=121, `100`=111 | 127 |
| 2 | `011`=85, `110`=85, `000`=68 | 79 |
| 3 | `010`=62 | 62 |

Counts fall monotonically with Hamming distance, which is the expected
signature of independent per-qubit errors: a single bit flip is likelier than
two, and two likelier than three. For comparison, the ideal simulation spreads
its ~0.8% error mass uniformly, about 32 counts per wrong state.

This is one run, so the ordering within a distance class should not be
over-read — but the between-class separation is well outside shot noise.

### Why the abstract circuit is misleading

The logical circuit for k=2 has depth 10. Transpiled to Sherbrooke's native
basis (`ecr, id, rz, sx, x`) and heavy-hex connectivity, it becomes depth 178
with 37 two-qubit gates — an 18x depth increase before a single gate is
executed. Two causes:

- **Basis decomposition.** The multi-controlled Z at the heart of both the
  oracle and the diffuser has no native implementation and expands into many
  two-qubit gates.
- **Connectivity.** Heavy-hex gives each qubit 2-3 neighbours, so the
  all-to-all interactions the algorithm assumes require SWAP insertion.

Quoting circuit depth without specifying a target device therefore says very
little about whether a circuit will run.

## On the oracle

The oracle is built from a *condition* on the register — "all qubits match this
pattern" — not from a lookup of the answer. It is a multi-controlled Z wrapped
in X gates on the positions that should be 0, so its gate count is linear in
register size and independent of the 2ⁿ states the register represents. One
application acts on the entire superposition.

For a known target this is a demonstration rather than a useful search, since
constructing the oracle requires the answer. In a real application the oracle
encodes satisfaction of constraints (a key that decrypts, an assignment
satisfying a formula) and the answer is never known in advance. The structure
of the circuit is unchanged; only the condition differs.

## Limitations

- 3 qubits is a demonstration scale. Classically trivial — a laptop checks 8
  states instantly. Grover's √N advantage only matters at sizes far beyond
  current hardware.
- The noise model is a calibration snapshot, not live hardware. Real devices
  drift between calibrations; expect measured results to differ.
- Single transpiler seed. Layout selection is stochastic; reported depths would
  vary across seeds, and no averaging was done.
- No error mitigation applied. Twirling or ZNE would narrow the ideal-noisy gap
  and are the obvious next step.
- Hardware figures are a single run of a single circuit (k=2) on one backend.
  No repeats, no error bars, and no sweep across iteration counts on hardware —
  the k=1/3/6 comparison remains simulation-only.
- The noise model and the hardware are different processor generations (Eagle
  vs Heron r2), which limits how directly the two columns can be compared.
- `results/hardware_results.json` is produced locally by `run_on_hardware.py`
  and is not committed; rerun it to regenerate.

## Reproducing

```bash
pip install -r requirements.txt
python experiments.py              # ideal + noise model, writes results/
IBM_QUANTUM_TOKEN=... python run_on_hardware.py   # real device, optional
```

- `grover.py` — oracle, diffuser, iteration scheduling
- `experiments.py` — simulation, noise model, transpilation analysis, plot
- `run_on_hardware.py` — submission to IBM Quantum
- `results/results.json` — full output including raw counts

Qiskit 2.6.3, qiskit-aer 0.18.4. Simulation is seeded for reproducibility
(`SEED = 1234`); hardware results are not reproducible by nature.
