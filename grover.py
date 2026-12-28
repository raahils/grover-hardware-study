"""Grover's algorithm: circuit construction and iteration scheduling.

The oracle here is built from a *condition* on the qubit register, not from a
lookup of the answer. For a bitstring target this condition is "all qubits
match this pattern", implemented as a multi-controlled Z wrapped in X gates on
the positions that should be 0. The gate count is linear in the register size
and independent of the 2**n states the register can hold.
"""

import numpy as np
from qiskit import QuantumCircuit


def optimal_iterations(n_qubits: int, n_marked: int = 1) -> int:
    """Grover iterations that maximise success probability.

    The state rotates by a fixed angle per iteration in the 2D subspace
    spanned by the marked and unmarked states, so the optimum is a rotation
    count, not a search length: (pi/4) * sqrt(N/M), rounded to nearest.
    Running past it rotates away from the target again.
    """
    N = 2 ** n_qubits
    theta = np.arcsin(np.sqrt(n_marked / N))
    return max(1, int(round((np.pi / 2 - theta) / (2 * theta))))


def success_probability(n_qubits: int, iterations: int, n_marked: int = 1) -> float:
    """Analytic success probability after k iterations, for comparison."""
    N = 2 ** n_qubits
    theta = np.arcsin(np.sqrt(n_marked / N))
    return float(np.sin((2 * iterations + 1) * theta) ** 2)


def _multi_controlled_z(qc: QuantumCircuit, qubits) -> None:
    """Phase flip on |11...1>. H-MCX-H is used instead of MCP because it
    transpiles to fewer two-qubit gates on hardware with a fixed basis."""
    *controls, target = qubits
    if not controls:
        qc.z(target)
        return
    qc.h(target)
    qc.mcx(controls, target)
    qc.h(target)


def oracle(n_qubits: int, marked_state: str) -> QuantumCircuit:
    """Flip the sign of the amplitude of `marked_state` (written q0 first)."""
    if len(marked_state) != n_qubits or set(marked_state) - {"0", "1"}:
        raise ValueError(f"marked_state must be {n_qubits} bits of 0/1")

    qc = QuantumCircuit(n_qubits, name="oracle")
    zeros = [i for i, bit in enumerate(marked_state) if bit == "0"]
    qc.x(zeros)
    _multi_controlled_z(qc, range(n_qubits))
    qc.x(zeros)
    return qc


def diffuser(n_qubits: int) -> QuantumCircuit:
    """Reflection about the uniform superposition."""
    qc = QuantumCircuit(n_qubits, name="diffuser")
    qc.h(range(n_qubits))
    qc.x(range(n_qubits))
    _multi_controlled_z(qc, range(n_qubits))
    qc.x(range(n_qubits))
    qc.h(range(n_qubits))
    return qc


def grover_circuit(n_qubits: int, marked_state: str, iterations: int = None,
                   measure: bool = True) -> QuantumCircuit:
    """Full Grover circuit: uniform start, k x (oracle + diffuser), measure."""
    if iterations is None:
        iterations = optimal_iterations(n_qubits)

    qc = QuantumCircuit(n_qubits, n_qubits if measure else 0)
    qc.h(range(n_qubits))

    orc, dif = oracle(n_qubits, marked_state), diffuser(n_qubits)
    for _ in range(iterations):
        qc.compose(orc, inplace=True)
        qc.compose(dif, inplace=True)

    if measure:
        qc.measure(range(n_qubits), range(n_qubits))
    return qc
