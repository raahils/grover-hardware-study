"""Grover on an ideal simulator, a calibrated noise model, and real hardware.

Three questions:
  1. Does the measured success probability match theory?        (ideal sim)
  2. How much does device noise cost?                           (noise model)
  3. Where does that cost come from?                            (transpilation)

The noise model and coupling map come from IBM calibration snapshots, so the
simulated degradation reflects a real device rather than a guessed error rate.
"""

import json
import numpy as np
from qiskit import transpile
from qiskit.quantum_info import Statevector
from qiskit_aer import AerSimulator
from qiskit_ibm_runtime.fake_provider import FakeSherbrooke

from grover import (grover_circuit, optimal_iterations, success_probability)

N_QUBITS = 3
MARKED = "101"
SHOTS = 8192
SEED = 1234


def iteration_sweep(n_qubits, marked, max_iters=6):
    """Exact amplitude of the marked state after each iteration count."""
    rows = []
    idx = int(marked[::-1], 2)          # Qiskit orders qubits little-endian
    for k in range(max_iters + 1):
        qc = grover_circuit(n_qubits, marked, iterations=k, measure=False)
        amp = Statevector(qc).data[idx]
        rows.append({
            "iterations": k,
            "amplitude": round(float(amp.real), 4),
            "probability": round(float(abs(amp) ** 2), 4),
            "analytic": round(success_probability(n_qubits, k), 4),
        })
    return rows


def run(backend, qc, shots=SHOTS, label=""):
    tqc = transpile(qc, backend, optimization_level=3, seed_transpiler=SEED)
    counts = backend.run(tqc, shots=shots, seed_simulator=SEED).result().get_counts()
    two_q = sum(v for k, v in tqc.count_ops().items() if k in ("cx", "ecr", "cz"))
    return {
        "label": label,
        "success_probability": round(counts.get(MARKED, 0) / shots, 4),
        "transpiled_depth": tqc.depth(),
        "two_qubit_gates": two_q,
        "counts": dict(sorted(counts.items(), key=lambda kv: -kv[1])),
    }


def depth_sweep(marked, iteration_counts=(1, 2, 3, 6)):
    """Ideal vs noisy success probability as circuit depth grows.

    The theoretically optimal iteration count is not the hardware-optimal one:
    the rotation keeps improving (and re-peaks), but every extra iteration adds
    two-qubit gates, and the noise penalty grows faster than the gain.
    """
    device = FakeSherbrooke()
    noisy, ideal = AerSimulator.from_backend(device), AerSimulator()
    rows = []
    for k in iteration_counts:
        qc = grover_circuit(N_QUBITS, marked, iterations=k)
        t_dev = transpile(qc, device, optimization_level=3, seed_transpiler=SEED)
        t_idl = transpile(qc, ideal, optimization_level=3, seed_transpiler=SEED)
        c_idl = ideal.run(t_idl, shots=SHOTS, seed_simulator=SEED).result().get_counts()
        c_dev = noisy.run(t_dev, shots=SHOTS, seed_simulator=SEED).result().get_counts()
        p_idl, p_dev = c_idl.get(marked, 0) / SHOTS, c_dev.get(marked, 0) / SHOTS
        rows.append({
            "iterations": k,
            "ideal": round(p_idl, 4),
            "noisy": round(p_dev, 4),
            "noise_penalty": round(p_idl - p_dev, 4),
            "retention": round(p_dev / p_idl, 4) if p_idl else None,
            "transpiled_depth": t_dev.depth(),
            "two_qubit_gates": sum(v for g, v in t_dev.count_ops().items()
                                   if g in ("ecr", "cx", "cz")),
        })
    return rows


def plot(sweep, path="results/noise_vs_depth.png"):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    k = [r["iterations"] for r in sweep]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.2))

    ax1.plot(k, [r["ideal"] for r in sweep], "o-", label="ideal simulator")
    ax1.plot(k, [r["noisy"] for r in sweep], "s-", label="fake_sherbrooke noise")
    ax1.axhline(1 / 2 ** N_QUBITS, ls=":", color="grey", label="random guessing")
    ax1.set_xlabel("Grover iterations"); ax1.set_ylabel("P(measure target)")
    ax1.set_title("Success probability"); ax1.legend(); ax1.set_ylim(0, 1.05)
    ax1.grid(alpha=.3)

    # Raw difference (ideal - noisy) is confounded by the ideal value itself,
    # so retention (noisy / ideal) is plotted instead: the fraction of the
    # algorithm's theoretical performance that survives device noise.
    ax2.plot([r["two_qubit_gates"] for r in sweep],
             [r["retention"] for r in sweep], "d-", color="crimson")
    for r in sweep:
        ax2.annotate(f"k={r['iterations']}",
                     (r["two_qubit_gates"], r["retention"]),
                     textcoords="offset points", xytext=(6, 6), fontsize=9)
    ax2.set_xlabel("two-qubit gates after transpilation")
    ax2.set_ylabel("noisy P / ideal P")
    ax2.set_title("Fraction of ideal performance retained")
    ax2.set_ylim(0, 1.05); ax2.grid(alpha=.3)

    fig.tight_layout(); fig.savefig(path, dpi=150)
    return path


def main():
    k_opt = optimal_iterations(N_QUBITS)
    qc = grover_circuit(N_QUBITS, MARKED, iterations=k_opt)

    device = FakeSherbrooke()
    results = {
        "configuration": {
            "n_qubits": N_QUBITS, "marked_state": MARKED,
            "search_space": 2 ** N_QUBITS, "optimal_iterations": k_opt,
            "shots": SHOTS, "noise_source": device.name,
        },
        "iteration_sweep": iteration_sweep(N_QUBITS, MARKED),
        "runs": [
            run(AerSimulator(), qc, label="ideal simulator"),
            run(AerSimulator.from_backend(device), qc, label=f"noise model ({device.name})"),
        ],
    }

    results["depth_sweep"] = depth_sweep(MARKED)

    classical = 1 / 2 ** N_QUBITS
    results["baselines"] = {
        "random_guess": round(classical, 4),
        "analytic_optimum": round(success_probability(N_QUBITS, k_opt), 4),
        "classical_queries_worst_case": 2 ** N_QUBITS - 1,
        "grover_oracle_queries": k_opt,
    }

    with open("results/results.json", "w") as f:
        json.dump(results, f, indent=2)

    cfg = results["configuration"]
    print(f"Grover search over {cfg['search_space']} states, target |{MARKED}>")
    print(f"Optimal iterations: {k_opt}\n")
    print(f"{'iters':>5} {'amplitude':>10} {'measured P':>11} {'analytic':>9}")
    for r in results["iteration_sweep"]:
        print(f"{r['iterations']:>5} {r['amplitude']:>10.4f} "
              f"{r['probability']:>11.4f} {r['analytic']:>9.4f}")
    print()
    print(f"{'backend':<32} {'P(success)':>11} {'depth':>7} {'2q gates':>9}")
    for r in results["runs"]:
        print(f"{r['label']:<32} {r['success_probability']:>11.4f} "
              f"{r['transpiled_depth']:>7} {r['two_qubit_gates']:>9}")
    print()
    print(f"{'iters':>5} {'ideal':>7} {'noisy':>7} {'retain':>7} {'depth':>6} {'2q':>5}")
    for r in results["depth_sweep"]:
        print(f"{r['iterations']:>5} {r['ideal']:>7.4f} {r['noisy']:>7.4f} "
              f"{r['retention']:>7.4f} {r['transpiled_depth']:>6} "
              f"{r['two_qubit_gates']:>5}")
    print(f"\nRandom guessing: {classical:.4f}")
    print("Plot:", plot(results["depth_sweep"]))
    return results


if __name__ == "__main__":
    main()
