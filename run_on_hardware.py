"""Run the same circuits on an IBM Quantum device and append the results.

Requires an IBM Quantum account. Set the token once in your shell:
    export IBM_QUANTUM_TOKEN="your-token"
Free-tier access gives limited monthly runtime, so this submits only the
optimal-iteration circuit by default.
"""

import json
import os
import sys

from qiskit import transpile
from qiskit_ibm_runtime import QiskitRuntimeService, SamplerV2

from grover import grover_circuit, optimal_iterations

N_QUBITS, MARKED, SHOTS = 3, "101", 4096


def main(iteration_counts=(2,)):
    token = os.environ.get("IBM_QUANTUM_TOKEN")
    if not token:
        sys.exit("Set IBM_QUANTUM_TOKEN first (see module docstring).")

    service = QiskitRuntimeService(channel="ibm_quantum_platform", token=token)
    backend = service.least_busy(operational=True, simulator=False)
    print(f"Backend: {backend.name} ({backend.num_qubits} qubits)")

    out = []
    for k in iteration_counts:
        qc = grover_circuit(N_QUBITS, MARKED, iterations=k)
        tqc = transpile(qc, backend, optimization_level=3)
        result = SamplerV2(mode=backend).run([tqc], shots=SHOTS).result()
        counts = result[0].data.c.get_counts()

        out.append({
            "backend": backend.name,
            "iterations": k,
            "success_probability": round(counts.get(MARKED, 0) / SHOTS, 4),
            "transpiled_depth": tqc.depth(),
            "two_qubit_gates": sum(v for g, v in tqc.count_ops().items()
                                   if g in ("ecr", "cx", "cz")),
            "counts": counts,
        })
        print(f"k={k}: P(success) = {out[-1]['success_probability']:.4f}")

    with open("results/hardware_results.json", "w") as f:
        json.dump(out, f, indent=2)
    print("Written to results/hardware_results.json")


if __name__ == "__main__":
    main()
